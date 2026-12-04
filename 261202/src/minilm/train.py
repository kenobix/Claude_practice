"""Deterministic, token-weighted training and recovery for the approved L1 model."""

from dataclasses import asdict, dataclass
import io
import json
import math
from pathlib import Path
import time
from typing import Callable

import torch
from torch import Tensor

from minilm.data import sha256
from minilm.model import DecoderLM, ModelConfig, next_token_loss
from minilm.tokenizer import SPECIAL_IDS, ByteBPE
from minilm.training_input import read_approved_training_input


VALIDATION_SHA256 = "76eb73a34e0dbbc022d3e9cd79b5a7003416a77f8afac04a8e6d3814ee1644e3"
MODEL_CONFIG_SHA256 = "0d0cb4c2bba51f4b2fd2bcb5b82c2b9cdf9cb79d0b0cf6a911922a86fb1cf0ae"
MODEL_PARAMETER_COUNT = 5_167_872
FORMAT = 1


@dataclass(frozen=True, slots=True)
class PilotConfig:
    dtype: str
    seed: int
    sequence_length: int
    microbatch: int
    accumulation_steps: int
    learning_rate: float
    adam_epsilon: float
    weight_decay: float
    lr_decay: float
    evaluate_every: int
    save_every: int
    max_tokens: int
    max_seconds: int

    def __post_init__(self) -> None:
        counts = (self.sequence_length, self.microbatch, self.accumulation_steps,
                  self.evaluate_every, self.save_every, self.max_tokens, self.max_seconds)
        if any(type(value) is not int or value < 1 for value in counts) or self.sequence_length < 2:
            raise ValueError("invalid pilot dimensions or budget")
        scalars = (self.learning_rate, self.adam_epsilon, self.weight_decay, self.lr_decay)
        if not all(math.isfinite(value) for value in scalars):
            raise ValueError("pilot controls must be finite")
        if self.dtype != "float32" or not 0 < self.max_tokens <= 1_000_000 or self.max_seconds > 7200:
            raise ValueError("pilot precision or budget is outside the registered configuration")
        if min(self.learning_rate, self.adam_epsilon, self.lr_decay) <= 0 or self.weight_decay < 0:
            raise ValueError("invalid optimizer or scheduler settings")


def configure() -> None:
    torch.use_deterministic_algorithms(True)
    torch.backends.fp32_precision = "ieee"
    torch.backends.cuda.matmul.fp32_precision = "ieee"
    torch.backends.cudnn.fp32_precision = "ieee"


def make_windows(texts: tuple[str, ...], tokenizer: ByteBPE, length: int) -> tuple[tuple[int, ...], ...]:
    windows = []
    for text in texts:
        ids = [SPECIAL_IDS["<bos>"], *tokenizer.encode(text), SPECIAL_IDS["<eos>"]]
        # Adjacent windows share the endpoint but predict disjoint next tokens.
        for start in range(0, len(ids) - 1, length - 1):
            windows.append(tuple(ids[start:start + length]))
    return tuple(windows)


@dataclass(frozen=True, slots=True)
class Corpus:
    train: tuple[tuple[int, ...], ...]
    validation: tuple[tuple[int, ...], ...]
    identity: dict[str, str]

    @property
    def epoch_tokens(self) -> int:
        return sum(len(window) - 1 for window in self.train)


def load_pilot(project: Path) -> tuple[PilotConfig, ModelConfig, Corpus]:
    pilot_raw = (project / "configs/pilot.json").read_bytes()
    config = PilotConfig(**json.loads(pilot_raw))
    model_raw = (project / "configs/l1.json").read_bytes()
    if sha256(model_raw) != MODEL_CONFIG_SHA256:
        raise ValueError("model configuration SHA-256 differs from accepted L1 settings")
    model_settings = json.loads(model_raw)
    model = ModelConfig(**model_settings["model"])
    if config.sequence_length > model.context_length:
        raise ValueError("pilot sequence exceeds model context")

    data_root = project / "data/l0-v1"
    approved = read_approved_training_input(data_root / "train/documents.jsonl")
    vocab = (project / "artifacts/l0-tokenizer-v1.json").read_bytes()
    vocabulary_hash = sha256(vocab)
    if vocabulary_hash != model_settings["tokenizer_sha256"]:
        raise ValueError("Tokenizer SHA-256 differs from approved input")
    tokenizer = ByteBPE.from_bytes(vocab)
    if tokenizer.vocab_size != model.vocab_size:
        raise ValueError("Tokenizer and model vocabulary sizes differ")

    validation = (data_root / "evaluation/validation/documents.jsonl").read_bytes()
    if sha256(validation) != VALIDATION_SHA256:
        raise ValueError("validation SHA-256 differs from approved input")
    validation_rows = [json.loads(line) for line in validation.splitlines()]
    if any(row["split"] != "validation" for row in validation_rows):
        raise ValueError("validation data includes another split")
    return config, model, Corpus(
        make_windows(approved.texts, tokenizer, config.sequence_length),
        make_windows(tuple(row["text"] for row in validation_rows), tokenizer, config.sequence_length),
        {
            "manifest": approved.manifest_sha256, "train": approved.train_sha256,
            "validation": VALIDATION_SHA256, "tokenizer": vocabulary_hash,
            "pilot_config": sha256(pilot_raw), "model_config": MODEL_CONFIG_SHA256,
        },
    )


def batch(windows: list[tuple[int, ...]], length: int, device: str) -> tuple[Tensor, Tensor]:
    ids = torch.full((len(windows), length), SPECIAL_IDS["<pad>"], dtype=torch.long)
    valid = torch.zeros_like(ids, dtype=torch.bool)
    for row, window in enumerate(windows):
        ids[row, :len(window)] = torch.tensor(window)
        valid[row, :len(window)] = True
    return ids.to(device), valid.to(device)


class NonFinite(RuntimeError):
    """The pending optimizer update must be discarded."""


class Trainer:
    def __init__(self, config: PilotConfig, model: ModelConfig, corpus: Corpus, device: str) -> None:
        if not corpus.train or config.sequence_length > model.context_length:
            raise ValueError("invalid corpus or model context")
        if device not in ("cpu", "cuda"):
            raise ValueError("expected cpu or one cuda device")
        torch.manual_seed(config.seed)
        self.model = DecoderLM(model).to(device=device, dtype=torch.float32)
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(), lr=config.learning_rate, eps=config.adam_epsilon,
            weight_decay=config.weight_decay, foreach=False, fused=False,
        )
        self.scheduler = torch.optim.lr_scheduler.ExponentialLR(self.optimizer, gamma=config.lr_decay)
        self.config, self.corpus, self.device = config, corpus, device
        self.signature = {
            "config": asdict(config), "model": asdict(model), "data": dict(corpus.identity),
            "device": device, "torch": str(torch.__version__),
        }
        self.step = self.tokens = self.epoch = self.offset = 0
        self.deadline: float | None = None
        self._permutation_epoch = -1
        self._permutation: list[int] = []

    def next_indices(self) -> tuple[list[int], tuple[int, int]]:
        epoch, offset = self.epoch, self.offset
        size = len(self.corpus.train)
        remaining = self.config.microbatch * self.config.accumulation_steps
        indexes = []
        while remaining:
            if self._permutation_epoch != epoch:
                generator = torch.Generator().manual_seed(self.config.seed + 1 + epoch)
                self._permutation = torch.randperm(size, generator=generator).tolist()
                self._permutation_epoch = epoch
            count = min(remaining, size - offset)
            indexes.extend(self._permutation[offset:offset + count])
            offset += count
            remaining -= count
            if offset == size:
                epoch, offset = epoch + 1, 0
        return indexes, (epoch, offset)

    def update(self, token_limit: int | None = None, trace: bool = False) -> dict | None:
        indices, position = self.next_indices()
        windows = [self.corpus.train[index] for index in indices]
        tokens = sum(len(window) - 1 for window in windows)
        if token_limit is not None and self.tokens + tokens > token_limit:
            return None
        self.model.train()
        self.optimizer.zero_grad(set_to_none=True)
        parameters = dict(self.model.named_parameters())
        initial = {name: value.detach().clone() for name, value in parameters.items()} if trace else {}
        output = {}
        total = torch.zeros((), device=self.device)
        microbatch = self.config.microbatch
        for offset in range(0, len(windows), microbatch):
            ids, valid = batch(windows[offset:offset + microbatch], self.config.sequence_length, self.device)
            logits = self.model(ids, valid)
            loss = next_token_loss(logits, ids, valid)
            total += loss.total.detach()
            (loss.total / tokens).backward()
            if trace:
                output[f"logits/{offset // microbatch}"] = logits.detach().cpu()

        gradients = {name: value.grad for name, value in parameters.items()}
        if any(value is None for value in gradients.values()):
            raise NonFinite("missing gradient")
        finite = [total.isfinite(), *(value.isfinite().all() for value in gradients.values())]
        if not torch.stack(finite).all().item():
            self.optimizer.zero_grad(set_to_none=True)
            raise NonFinite("non-finite loss or gradient")
        if trace:
            output.update({f"grad/{name}": value.detach().cpu() for name, value in gradients.items()})
        self.optimizer.step()
        if not torch.stack([value.isfinite().all() for value in parameters.values()]).all().item():
            raise NonFinite("non-finite updated parameter")
        self.scheduler.step()
        self.step += 1
        self.tokens += tokens
        self.epoch, self.offset = position
        if trace:
            output["loss"] = (total / tokens).cpu()
            for name, value in parameters.items():
                output[f"weight/{name}"] = value.detach().cpu().clone()
                output[f"delta/{name}"] = (value.detach() - initial[name]).cpu()
        return {
            "step": self.step, "tokens": self.tokens, "step_tokens": tokens,
            "loss": total.item() / tokens, "samples": indices, "trace": output,
        }

    @torch.inference_mode()
    def evaluate(self) -> dict:
        self.model.eval()
        total = tokens = 0
        size = self.config.microbatch
        for start in range(0, len(self.corpus.validation), size):
            ids, valid = batch(list(self.corpus.validation[start:start + size]), self.config.sequence_length, self.device)
            loss = next_token_loss(self.model(ids, valid), ids, valid)
            total += loss.total.item()
            tokens += loss.tokens
        if tokens == 0 or not math.isfinite(total):
            raise NonFinite("invalid validation loss or denominator")
        return {"loss_sum": total, "tokens": tokens, "mean_loss": total / tokens}

    def snapshot(self) -> dict:
        return {
            "format": FORMAT, "signature": self.signature, "step": self.step, "tokens": self.tokens,
            "epoch": self.epoch, "offset": self.offset, "deadline": self.deadline,
            "model": self.model.state_dict(), "optimizer": self.optimizer.state_dict(),
            "scheduler": self.scheduler.state_dict(), "cpu_rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state() if self.device == "cuda" else None,
        }

    def dump(self) -> bytes:
        buffer = io.BytesIO()
        torch.save(self.snapshot(), buffer)
        return buffer.getvalue()

    def restore(self, payload: bytes) -> None:
        state = decode_checkpoint(payload)
        if state["signature"] != self.signature:
            raise ValueError("checkpoint input, Tokenizer, device or configuration differs")
        if not 0 <= state["offset"] < len(self.corpus.train):
            raise ValueError("invalid checkpoint sampler offset")
        self.model.load_state_dict(state["model"])
        self.optimizer.load_state_dict(state["optimizer"])
        self.scheduler.load_state_dict(state["scheduler"])
        self.step, self.tokens, self.epoch, self.offset = (
            state["step"], state["tokens"], state["epoch"], state["offset"],
        )
        self.deadline = state["deadline"]
        torch.set_rng_state(state["cpu_rng"])
        if self.device == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])


def decode_checkpoint(payload: bytes) -> dict:
    state = torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)
    fields = ("signature", "model", "optimizer", "scheduler", "cpu_rng", "cuda_rng", "deadline")
    if state.get("format") != FORMAT or any(field not in state for field in fields):
        raise ValueError("invalid checkpoint format")
    if any(type(state.get(key)) is not int or state[key] < 0 for key in ("step", "tokens", "epoch", "offset")):
        raise ValueError("invalid checkpoint counters")
    return state


def run_training(
    trainer: Trainer,
    save: Callable[[bytes], str],
    emit: Callable[[dict], None],
    stop_requested: Callable[[], bool],
    *,
    step_limit: int | None = None,
    clock: Callable[[], float] = time.time,
) -> str:
    """Train only at complete update boundaries and retain the last good save."""
    from minilm.checkpoint import CapacityError

    if trainer.deadline is None:
        trainer.deadline = clock() + trainer.config.max_seconds
    started = trainer.deadline - trainer.config.max_seconds
    saved_step = trainer.step
    reason = "step_limit"
    try:
        if trainer.step == 0:
            emit({"event": "checkpoint", "step": 0, "sha256": save(trainer.dump())})
        while True:
            if stop_requested():
                reason = "signal"
                break
            if clock() >= trainer.deadline:
                reason = "time_limit"
                break
            if step_limit is not None and trainer.step >= step_limit:
                break
            event = trainer.update(token_limit=trainer.config.max_tokens)
            if event is None:
                reason = "token_limit"
                break
            del event["trace"]
            emit({"event": "update", "elapsed_seconds": clock() - started, **event})
            if stop_requested() or clock() >= trainer.deadline:
                continue
            if trainer.step % trainer.config.evaluate_every == 0:
                emit({"event": "evaluation", "step": trainer.step, **trainer.evaluate()})
            if trainer.step % trainer.config.save_every == 0:
                emit({"event": "checkpoint", "step": trainer.step, "sha256": save(trainer.dump())})
                saved_step = trainer.step
        if trainer.step != saved_step:
            emit({"event": "checkpoint", "step": trainer.step, "sha256": save(trainer.dump())})
    except NonFinite:
        reason = "nonfinite"
    except CapacityError:
        reason = "disk_space"
    except torch.cuda.OutOfMemoryError:
        reason = "oom"
    emit({"event": "stop", "reason": reason, "step": trainer.step, "tokens": trainer.tokens})
    return reason
