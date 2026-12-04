"""CPU FP32 reference generation and an equivalent per-layer KV cache."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from time import perf_counter

import torch
from torch import Tensor
from torch.nn import functional as F

from minilm.model import DecoderLM
from minilm.tokenizer import SPECIAL_IDS, ByteBPE


PAD = SPECIAL_IDS["<pad>"]
BOS = SPECIAL_IDS["<bos>"]
EOS = SPECIAL_IDS["<eos>"]


@dataclass(frozen=True, slots=True)
class Generation:
    token_ids: tuple[int, ...]
    stop: str

    @property
    def eos(self) -> bool:
        return self.stop == "eos"


@dataclass(frozen=True, slots=True)
class GenerationRun:
    rows: tuple[Generation, ...]
    prefill_seconds: float
    ttft_seconds: float | None
    tpot_seconds: float | None
    total_seconds: float
    cache_bytes: int
    cache_capacity: int


def _check_model(model: DecoderLM) -> None:
    if model.training or model.config.vocab_size <= EOS:
        raise ValueError("generation requires an eval model with special token IDs")
    if any(p.device.type != "cpu" or p.dtype != torch.float32 for p in model.parameters()):
        raise ValueError("generation requires a CPU FP32 model")


def encode_prompts(tokenizer: ByteBPE, prompts: Sequence[str]) -> tuple[tuple[int, ...], ...]:
    if not isinstance(prompts, Sequence) or isinstance(prompts, (str, bytes)) or not prompts:
        raise ValueError("prompts must be a nonempty sequence of strings")
    if any(not isinstance(prompt, str) for prompt in prompts):
        raise ValueError("prompts must be strings")
    return tuple((BOS, *tokenizer.encode(prompt)) for prompt in prompts)


def pack(rows: Sequence[Sequence[int]]) -> tuple[Tensor, Tensor]:
    """Right-pad the current contexts and return the corresponding mask."""
    ids = torch.full((len(rows), max(map(len, rows))), PAD, dtype=torch.long, device="cpu")
    valid = torch.zeros_like(ids, dtype=torch.bool)
    for row, tokens in enumerate(rows):
        ids[row, :len(tokens)] = torch.tensor(tokens, dtype=torch.long, device="cpu")
        valid[row, :len(tokens)] = True
    return ids, valid


def _check_ids(ids: Tensor, valid: Tensor, vocab_size: int) -> None:
    if (ids.dtype != torch.long or ids.device.type != "cpu" or valid.dtype != torch.bool
            or valid.device != ids.device or valid.shape != ids.shape):
        raise ValueError("expected CPU token IDs and a matching boolean mask")
    if ((ids <= PAD) & valid).any() or (ids >= vocab_size).any() or (ids[~valid] != PAD).any():
        raise ValueError("invalid token ID or padding")


def _reference_step(model: DecoderLM, rows: Sequence[Sequence[int]]) -> Tensor:
    ids, valid = pack(rows)
    return model(ids, valid)[torch.arange(len(rows), device="cpu"), valid.sum(dim=1) - 1]


def _greedy(scores: Tensor) -> list[int]:
    if not torch.isfinite(scores).all():
        raise ValueError("non-finite generation logits")
    # EOS and text tokens are eligible. argmax resolves an exact tie by lowest ID.
    return (scores[:, EOS:].argmax(dim=-1) + EOS).tolist()


@torch.inference_mode()
def generate_ids(
    model: DecoderLM, prompts: Sequence[Sequence[int]], max_new_tokens: int, *, use_cache: bool = False,
) -> GenerationRun:
    start = perf_counter()
    _check_model(model)
    if (type(max_new_tokens) is not int or max_new_tokens < 0
            or not isinstance(prompts, Sequence) or not prompts):
        raise ValueError("expected nonempty prompts and a nonnegative integer generation limit")
    context = model.config.context_length
    for row in prompts:
        if not isinstance(row, Sequence) or not row or any(type(token) is not int for token in row) or row[0] != BOS:
            raise ValueError("each prompt must begin with BOS and contain integer token IDs")
        if len(row) > context:
            raise ValueError("prompt exceeds context length")
        if any(not EOS < token < model.config.vocab_size for token in row[1:]):
            raise ValueError("prompt after BOS must consist of text token IDs")

    contexts = [list(row) for row in prompts]
    generated = [list() for _ in contexts]
    stops = ["max_new_tokens" if max_new_tokens == 0 else "context" if len(row) == context else None
             for row in contexts]
    active = [index for index, stop in enumerate(stops) if stop is None]
    prefill_seconds = 0.0
    first_token_at = None
    rounds = 0
    cache = None
    if active:
        prefill_start = perf_counter()
        if use_cache:
            capacity = max(min(context, len(row) + max_new_tokens) for row in contexts)
            cache = KVCache(model, len(contexts), capacity)
            ids, valid = pack(contexts)
            scores = cache.prefill(ids, valid)[torch.arange(len(contexts), device="cpu"), valid.sum(1) - 1]
        else:
            scores = _reference_step(model, contexts)
        prefill_seconds = perf_counter() - prefill_start

    while active:
        for index, token in zip(active, _greedy(scores[active]), strict=True):
            if token == EOS:
                stops[index] = "eos"
                continue
            contexts[index].append(token)
            generated[index].append(token)
            if len(generated[index]) == max_new_tokens:
                stops[index] = "max_new_tokens"
            elif len(contexts[index]) == context:
                stops[index] = "context"
        rounds += 1
        last_token_at = perf_counter()
        if first_token_at is None:
            first_token_at = last_token_at
        active = [index for index in active if stops[index] is None]
        if not active:
            break
        if cache is None:
            scores = _reference_step(model, contexts)
        else:
            next_ids = torch.full((len(contexts),), PAD, dtype=torch.long, device="cpu")
            next_ids[active] = torch.tensor([contexts[index][-1] for index in active], device="cpu")
            scores = cache.decode(next_ids, next_ids.ne(PAD))
    rows = tuple(Generation(tuple(tokens), stop) for tokens, stop in zip(generated, stops, strict=True))
    ttft = first_token_at - start if first_token_at is not None else None
    tpot = (last_token_at - first_token_at) / (rounds - 1) if rounds > 1 else None
    return GenerationRun(rows, prefill_seconds, ttft, tpot, perf_counter() - start,
                         cache.allocated_bytes if cache else 0, cache.capacity if cache else 0)


def generate_text(
    model: DecoderLM, tokenizer: ByteBPE, prompts: Sequence[str], max_new_tokens: int, *,
    use_cache: bool = False,
) -> GenerationRun:
    if tokenizer.vocab_size != model.config.vocab_size:
        raise ValueError("Tokenizer and model vocabulary sizes differ")
    return generate_ids(model, encode_prompts(tokenizer, prompts), max_new_tokens, use_cache=use_cache)


class KVCache:
    """One inference batch, with compact positions and fixed capacity per row."""

    def __init__(self, model: DecoderLM, batch_size: int, capacity: int) -> None:
        _check_model(model)
        config = model.config
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("cache batch size must be a positive integer")
        if type(capacity) is not int or not 1 <= capacity <= config.context_length:
            raise ValueError("cache capacity must be within the model context")
        self._model = model
        self._storage = torch.zeros(
            config.layers, 2, batch_size, config.heads, capacity, config.width // config.heads,
            dtype=torch.float32, device="cpu",
        )
        self._lengths = None

    @property
    def capacity(self) -> int:
        return self._storage.shape[-2]

    @property
    def allocated_bytes(self) -> int:
        return self._storage.untyped_storage().nbytes()

    def reset(self) -> None:
        self._lengths = None

    @torch.inference_mode()
    def prefill(self, ids: Tensor, valid: Tensor) -> Tensor:
        if self._lengths is not None:
            raise ValueError("cache already has a prefill; reset before reuse")
        if ids.ndim != 2 or ids.shape[0] != self._storage.shape[2] or ids.shape[1] == 0:
            raise ValueError("prefill requires a nonempty input matching the cache batch")
        length = ids.shape[1]
        if length > self.capacity:
            raise ValueError("prefill exceeds cache capacity")
        _check_ids(ids, valid, self._model.config.vocab_size)
        if not valid[:, 0].all() or ((~valid[:, :-1]) & valid[:, 1:]).any():
            raise ValueError("prefill requires nonempty right-padded rows")
        positions = torch.arange(length, device="cpu")
        allowed = ((positions[:, None] >= positions) & valid[:, None, :])[:, None, :, :]

        def write(destination: Tensor, update: Tensor) -> None:
            destination[:, :, :length].copy_(update)

        output = self._forward(ids, valid, positions, allowed, length, write)
        self._lengths = valid.sum(dim=1)
        return output

    @torch.inference_mode()
    def decode(self, ids: Tensor, active: Tensor) -> Tensor:
        lengths = self._lengths
        if lengths is None:
            raise ValueError("decode requires prefill")
        if ids.shape != lengths.shape:
            raise ValueError("decode requires one ID per cache row")
        _check_ids(ids, active, self._model.config.vocab_size)
        if not active.any():
            raise ValueError("decode requires at least one active row")
        if (lengths[active] >= self.capacity).any():
            raise ValueError("decode exceeds cache capacity")

        rows = active.nonzero(as_tuple=True)[0]
        slots = lengths[rows]
        next_lengths = lengths + active
        occupied = int(next_lengths.max())
        allowed = torch.arange(occupied, device="cpu")[None, :] < next_lengths[:, None]
        positions = lengths.masked_fill(~active, 0)

        def write(destination: Tensor, update: Tensor) -> None:
            destination[rows, :, slots, :] = update[rows, :, 0, :]

        output = self._forward(ids[:, None], active[:, None], positions[:, None],
                               allowed[:, None, None, :], occupied, write)
        self._lengths = next_lengths
        return output[:, 0]

    def _forward(
        self, ids: Tensor, valid: Tensor, positions: Tensor, allowed: Tensor, occupied: int,
        write: Callable[[Tensor, Tensor], None],
    ) -> Tensor:
        model = self._model
        batch, length = ids.shape
        x = model.token_embedding(ids) + model.position_embedding(positions)
        # Reuse the trained projections; only attention's key/value source changes.
        for block, (keys, values) in zip(model.blocks, self._storage, strict=True):
            attention = block.attention
            hidden = block.attention_norm(x)
            qkv = attention.qkv(hidden).reshape(batch, length, 3, attention.heads, attention.head_width)
            query, key, value = qkv.permute(2, 0, 3, 1, 4).unbind(0)
            write(keys, key)
            write(values, value)
            scores = (query @ keys[:, :, :occupied].transpose(-2, -1)) * attention.scale
            weights = scores.masked_fill(~allowed, float("-inf")).softmax(dim=-1)
            attended = (weights @ values[:, :, :occupied]).transpose(1, 2).reshape_as(x)
            x = x + attention.out(attended)
            x = x + block.mlp(block.mlp_norm(x))
        logits = F.linear(model.final_norm(x), model.token_embedding.weight)
        return logits.masked_fill(~valid[:, :, None], 0.0)


if __name__ == "__main__":
    from minilm.inference_bench import main

    raise SystemExit(main())
