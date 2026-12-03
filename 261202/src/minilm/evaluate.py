"""Evaluate frozen MiniLM models on CPU without training or choosing on test."""

import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import resource
import sys
import time

import torch
from torch import Tensor
from torch.nn import functional as F

from minilm.checkpoint import CheckpointStore
from minilm.data import SPLIT_PATHS, json_line, sha256
from minilm.model import DecoderLM, ModelConfig, next_token_loss
from minilm.tokenizer import BYTE_OFFSET, SPECIAL_IDS, ByteBPE
from minilm.train import batch, configure, decode_checkpoint, load_pilot, make_windows


PROJECT = Path(__file__).resolve().parents[2]
POLICY_SHA256 = "4cc58ce5641f099c31354238f23f68ed9a6e1c3f556ddae67598d860a79d9a25"
MODULES = ("evaluate", "checkpoint", "data", "model", "synthetic", "tokenizer", "train", "training_input")
FROZEN = "frozen-test.json"


def checked_bytes(path: Path, expected: str, label: str) -> bytes:
    raw = path.read_bytes()
    if sha256(raw) != expected:
        raise ValueError(f"{label} SHA-256 differs")
    return raw


def initial_model(config: ModelConfig, seed: int) -> DecoderLM:
    with torch.random.fork_rng(devices=[]), torch.device("cpu"):
        torch.default_generator.manual_seed(seed)
        return DecoderLM(config).eval()


def tensor_fingerprint(tensors: dict[str, Tensor]) -> str:
    digest = hashlib.sha256()
    for name, tensor in sorted(tensors.items()):
        value = tensor.detach().cpu().contiguous()
        digest.update(json_line([name, str(value.dtype), list(value.shape)]))
        digest.update(memoryview(value.numpy()).cast("B"))
    return digest.hexdigest()


def load_weights(store: CheckpointStore, entry: dict, signature: dict) -> dict:
    payload = store.read(entry["generation"])
    if sha256(payload) != entry["sha256"]:
        raise ValueError("checkpoint SHA-256 differs")
    state = decode_checkpoint(payload)
    if state["signature"] != signature or (state["step"], state["tokens"]) != (entry["step"], entry["tokens"]):
        raise ValueError("checkpoint signature or counters differ")
    weights = state["model"]
    if any(tensor.dtype != torch.float32 for tensor in weights.values()):
        raise ValueError("checkpoint weights must be FP32")
    return weights


def unigram_counts(windows, size: int) -> Tensor:
    counts = Counter(target for window in windows for target in window[1:])
    if not counts or min(counts) < SPECIAL_IDS["<eos>"] or max(counts) >= size:
        raise ValueError("invalid train targets for Unigram")
    return torch.tensor([counts[token] for token in range(size)], dtype=torch.int64)


def unigram_predictor(counts: Tensor, alpha: int):
    log_counts = (counts.to(torch.float64) + alpha).log()

    def predict(ids: Tensor, _valid: Tensor) -> Tensor:
        return log_counts.expand(*ids.shape, -1)

    return predict


def resources() -> dict:
    host = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, value = line.split(":", 1)
        if name in ("MemAvailable", "SwapTotal", "SwapFree"):
            host[name] = int(value.split()[0])
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {"available_kib": host["MemAvailable"], "swap_kib": host["SwapTotal"] - host["SwapFree"],
            "peak_rss_kib": usage.ru_maxrss, "user_seconds": usage.ru_utime, "system_seconds": usage.ru_stime}


class Budget:
    def __init__(self, policy: dict) -> None:
        self.policy = policy
        self.start = time.monotonic()
        self.initial = resources()
        self.min_available = self.initial["available_kib"]
        self.check()

    def check(self) -> None:
        state = resources()
        self.min_available = min(self.min_available, state["available_kib"])
        if self.min_available < self.policy["min_available_kib"] or state["peak_rss_kib"] > self.policy["max_rss_kib"]:
            raise RuntimeError("CPU evaluation memory budget exceeded")
        if state["swap_kib"] != self.initial["swap_kib"]:
            raise RuntimeError("WSL Swap usage changed")
        if time.monotonic() - self.start >= self.policy["max_wall_seconds"]:
            raise RuntimeError("CPU evaluation time budget exceeded")

    def result(self) -> dict:
        return {"elapsed_seconds": time.monotonic() - self.start,
                "min_available_kib": self.min_available, **resources()}


def metrics(nll: float, tokens: int) -> dict:
    if tokens <= 0 or not math.isfinite(nll):
        raise ValueError("empty denominator or non-finite NLL")
    mean = nll / tokens
    try:
        perplexity = math.exp(mean)
    except OverflowError as error:
        raise ValueError("non-finite perplexity") from error
    return {"nll": nll, "tokens": tokens, "mean_nll": mean, "perplexity": perplexity}


@torch.inference_mode()
def score(predict, windows, length: int, batch_size: int, *, budget, atol: float, rtol: float) -> dict:
    start = time.monotonic()
    totals, reference_totals = [], []
    tokens = 0
    max_delta = 0.0
    for offset in range(0, len(windows), batch_size):
        budget()
        ids, valid = batch(list(windows[offset:offset + batch_size]), length, "cpu")
        logits = predict(ids, valid).double()
        paired = valid[:, :-1] & valid[:, 1:]
        reference_logits = logits[:, :-1][paired]
        if not torch.isfinite(reference_logits).all().item():
            raise ValueError("non-finite logits on an evaluated position")
        loss = next_token_loss(logits, ids, valid)
        reference_targets = ids[:, 1:][paired]
        reference = F.cross_entropy(reference_logits, reference_targets, reduction="sum").item()
        actual = loss.total.item()
        if loss.tokens != reference_targets.numel() or not math.isclose(actual, reference, abs_tol=atol, rel_tol=rtol):
            raise ValueError("CPU reference NLL or denominator differs")
        max_delta = max(max_delta, abs(actual - reference))
        totals.append(actual)
        reference_totals.append(reference)
        tokens += loss.tokens
    estimate = metrics(math.fsum(totals), tokens)
    budget()
    return {**estimate, "reference_nll": math.fsum(reference_totals), "reference_max_batch_abs": max_delta,
            "seconds": time.monotonic() - start, "resources_after": resources()}


def score_model(model: DecoderLM, windows, config, policy: dict, budget: Budget, weights_sha256: str) -> dict:
    result = score(model, windows, config.sequence_length, config.microbatch, budget=budget.check,
                   atol=policy["reference_atol"], rtol=policy["reference_rtol"])
    if tensor_fingerprint(model.state_dict()) != weights_sha256:
        raise ValueError("model weights changed during evaluation")
    return {**result, "weights_sha256": weights_sha256, "weights_unchanged": True}


def select_checkpoint(results: dict, candidates: dict) -> str:
    return min(candidates, key=lambda name: (results[name]["mean_nll"], candidates[name]["step"]))


def read_frozen(run: Path, approval_digest: str, identity: dict, candidates: dict) -> dict:
    frozen = json.loads(checked_bytes(run / FROZEN, approval_digest, "approved frozen evaluation"))
    name = frozen.get("selected")
    if (frozen.get("identity") != identity or name not in candidates
            or frozen.get("selected_checkpoint") != candidates[name]):
        raise ValueError("frozen test identity differs")
    return frozen


def load_test_windows(data_root: Path, tokenizer: ByteBPE, length: int, policy: dict):
    payload = checked_bytes(data_root / SPLIT_PATHS["test"], policy["test_sha256"], "test input")
    rows = [json.loads(line) for line in payload.splitlines()]
    if len(rows) != policy["test_documents"] or any(row["split"] != "test" for row in rows):
        raise ValueError("unexpected test document count or split")
    return make_windows(tuple(row["text"] for row in rows), tokenizer, length)


@torch.inference_mode()
def fixed_examples(model: DecoderLM, tokenizer: ByteBPE, settings: dict, budget: Budget) -> list[dict]:
    examples = []
    for prompt in settings["prompts"]:
        context = [SPECIAL_IDS["<bos>"], *tokenizer.encode(prompt)]
        continuation = []
        reason = "max_new_tokens"
        for _ in range(settings["max_new_tokens"]):
            budget.check()
            if len(context) >= model.config.context_length:
                reason = "context"
                break
            scores = model(torch.tensor([context], dtype=torch.long))[0, -1]
            if not torch.isfinite(scores).all().item():
                raise ValueError("non-finite logits in fixed example")
            # EOS and text tokens are eligible; torch.argmax takes the lowest ID on ties.
            token = SPECIAL_IDS["<eos>"] + scores[SPECIAL_IDS["<eos>"]:].argmax().item()
            if token == SPECIAL_IDS["<eos>"]:
                reason = "eos"
                break
            context.append(token)
            continuation.append(token)
        raw = b"".join(tokenizer.byte_vocabulary[token - BYTE_OFFSET] for token in continuation)
        examples.append({"prompt": prompt, "token_ids": continuation,
                         "continuation": raw.decode("utf-8", errors="replace"), "stop": reason})
    return examples


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False, allow_nan=False, sort_keys=True), flush=True)


def run_evaluation(args) -> int:
    if not args.run.is_dir() or args.run.stat().st_mode & 0o077:
        raise ValueError("--run must be an existing private directory")
    policy = json.loads(checked_bytes(PROJECT / "configs/l3.json", POLICY_SHA256, "L3 policy"))
    if sys.version_info[:3] != (3, 12, 3) or str(torch.__version__) != "2.15.0+cu132":
        raise ValueError("expected the fixed G1 Python and PyTorch")
    torch.set_default_dtype(torch.float32)
    torch.set_num_threads(policy["threads"])
    torch.set_num_interop_threads(policy["interop_threads"])
    configure()
    budget = Budget(policy)
    config, model_config, corpus = load_pilot(PROJECT)
    if config.seed != policy["initial_seed"]:
        raise ValueError("initial seed differs from the training run")
    identity = {
        "policy_sha256": POLICY_SHA256, "python": sys.version.split()[0], "torch": str(torch.__version__),
        "inputs": corpus.identity,
        "code": {name: sha256((PROJECT / "src/minilm" / f"{name}.py").read_bytes()) for name in MODULES},
        "expected_test_sha256": policy["test_sha256"],
    }
    signature = {"config": asdict(config), "model": asdict(model_config), "data": corpus.identity,
                 "device": "cuda", "torch": str(torch.__version__)}
    candidates = policy["checkpoints"]
    frozen = read_frozen(args.run, args.confirm_test, identity, candidates) if args.split == "test" else None
    store = CheckpointStore(args.checkpoints)
    baseline = initial_model(model_config, policy["initial_seed"])
    counts = unigram_counts(corpus.train, model_config.vocab_size)
    if counts.sum().item() != corpus.epoch_tokens:
        raise ValueError("Unigram train denominator differs")
    fingerprints = {"initial": tensor_fingerprint(baseline.state_dict()),
                    "unigram": tensor_fingerprint({"counts": counts})}

    def prepare_checkpoint(name: str) -> DecoderLM:
        model = initial_model(model_config, policy["initial_seed"])
        model.load_state_dict(load_weights(store, candidates[name], signature), strict=True)
        return model

    if frozen is None:
        windows = corpus.validation
        documents = policy["validation_documents"]
        names = list(candidates)
        expected_tokens = policy["validation_tokens"]
    else:
        names = [frozen["selected"]]
        selected = prepare_checkpoint(names[0])
        fingerprints[names[0]] = tensor_fingerprint(selected.state_dict())
        if fingerprints != frozen.get("fingerprints"):
            raise ValueError("frozen model or Unigram weights differ")
        tokenizer = ByteBPE.from_bytes(checked_bytes(
            PROJECT / "artifacts/l0-tokenizer-v1.json", corpus.identity["tokenizer"], "Tokenizer",
        ))
        with (args.run / "test-started.json").open("xb") as marker:
            marker.write(json_line({"frozen_sha256": args.confirm_test}))
        windows = load_test_windows(PROJECT / "data/l0-v1", tokenizer, config.sequence_length, policy)
        documents = policy["test_documents"]
        expected_tokens = sum(len(window) - 1 for window in windows)

    emit({"event": "evaluation_start", "split": args.split, "documents": documents,
          "windows": len(windows), "expected_tokens": expected_tokens, "identity": identity})
    results = {
        "initial": score_model(baseline, windows, config, policy, budget, fingerprints["initial"]),
        "unigram": score(unigram_predictor(counts, policy["unigram_alpha"]), windows,
                         config.sequence_length, config.microbatch, budget=budget.check,
                         atol=policy["reference_atol"], rtol=policy["reference_rtol"]),
    }
    del baseline
    for name in names:
        model = prepare_checkpoint(name) if frozen is None else selected
        fingerprints[name] = tensor_fingerprint(model.state_dict())
        results[name] = score_model(model, windows, config, policy, budget, fingerprints[name])
        del model
    for name, result in results.items():
        if result["tokens"] != expected_tokens:
            raise ValueError("evaluation token denominator differs")
        emit({"event": "metric", "split": args.split, "model": name, **result})
    if frozen is None:
        chosen = select_checkpoint(results, candidates)
        record = {"identity": identity, "selected": chosen, "selected_checkpoint": candidates[chosen],
                  "fingerprints": {name: fingerprints[name] for name in ("initial", "unigram", chosen)},
                  "selection_rule": policy["selection"], "pass_condition": policy["pass_condition"]}
        payload = json_line(record)
        with (args.run / FROZEN).open("xb") as file:
            file.write(payload)
        emit({"event": "selection", "selected": chosen, "frozen_sha256": sha256(payload),
              "fingerprints": fingerprints, "resources": budget.result()})
        return 0

    examples = fixed_examples(selected, tokenizer, policy["generation"], budget)
    if tensor_fingerprint(selected.state_dict()) != fingerprints[names[0]]:
        raise ValueError("model weights changed during the fixed examples")
    passed = results[names[0]]["mean_nll"] < results["initial"]["mean_nll"]
    emit({"event": "test_result", "selected": names[0], "passed": passed, "examples": examples,
          "delta_to_unigram": results[names[0]]["mean_nll"] - results["unigram"]["mean_nll"],
          "resources": budget.result()})
    return 0 if passed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--checkpoints", type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test"), required=True)
    parser.add_argument("--confirm-test", help="SHA-256 of the individually approved frozen test evaluation")
    args = parser.parse_args()
    if (args.split == "test") != bool(args.confirm_test):
        parser.error("--confirm-test is required for test and unavailable for validation")
    try:
        return run_evaluation(args)
    except (OSError, ValueError, RuntimeError) as error:
        emit({"event": "failed", "reason": str(error)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
