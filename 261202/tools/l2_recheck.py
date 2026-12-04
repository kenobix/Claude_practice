"""Bounded G3.2–G3.4 recheck for the approved model and pilot configuration."""

import argparse
import fcntl
import hashlib
import json
import math
from pathlib import Path
import time

import torch

from l1_gpu_check import nvidia_query, resource_snapshot
from minilm.checkpoint import exchange
from minilm.model import next_token_loss
from minilm.train import (
    MODEL_PARAMETER_COUNT, Corpus, Trainer, configure, decode_checkpoint, load_pilot, run_training,
)


PROJECT = Path(__file__).resolve().parents[1]
ATOL, RTOL = 1e-5, 1e-4
MEASURE_SECONDS = 300
WARMUP_STEPS = 20
INTERVAL_SECONDS = 15


def emit(**fields) -> None:
    print(json.dumps(fields, allow_nan=False, sort_keys=True), flush=True)


def synchronize(device: str) -> None:
    if device == "cuda":
        torch.cuda.synchronize()


def measured_resources(baseline: dict | None = None) -> dict:
    state = resource_snapshot()
    power = nvidia_query("--query-gpu=power.draw,power.limit")
    if len(power) != 1:
        raise RuntimeError("expected one GPU power record")
    for label, value in zip(("power_w", "power_limit_w"), power[0].split(","), strict=True):
        field = value.strip()
        state[label] = None if field in ("N/A", "[N/A]", "[Not Supported]") else float(field)
    watts, limit = state["power_w"], state["power_limit_w"]
    if watts is not None and limit is not None and watts > limit:
        raise RuntimeError(f"GPU power limit reached: {state}")
    if baseline is not None and state["swap_used_kib"] != baseline["swap_used_kib"]:
        raise RuntimeError(f"swap usage changed: {state}")
    return state


def difference(actual: dict, expected: dict) -> dict:
    if actual.keys() != expected.keys():
        raise AssertionError("different tensor names")
    result = {}
    for name, reference in expected.items():
        observed = actual[name]
        if observed.shape != reference.shape or observed.dtype != reference.dtype:
            raise AssertionError(f"shape or dtype mismatch: {name}")
        if not torch.isfinite(observed).all() or not torch.isfinite(reference).all():
            raise AssertionError(f"non-finite comparison tensor: {name}")
        error = (observed - reference).abs()
        result[name] = {
            "max_abs": error.max().item(),
            "mismatches": int((error > ATOL + RTOL * reference.abs()).sum().item()),
        }
    return result


def check_loss_kernel(device: str) -> None:
    if not torch.are_deterministic_algorithms_enabled() or torch.is_deterministic_algorithms_warn_only_enabled():
        raise AssertionError("expected strict deterministic algorithms")
    emit(id="G3.2-loss-kernel", device=device, status="START", deterministic=True, warn_only=False)

    def trace(target_device: str) -> dict:
        ids = torch.tensor([[1, 2, 4, 3, 4], [2, 2, 3, 1, 1]], device=target_device)
        valid = torch.tensor(
            [[True, True, False, True, True], [True, True, True, False, False]], device=target_device,
        )
        logits = torch.arange(50, dtype=torch.float32, device=target_device).reshape(2, 5, 5) / 16
        logits.requires_grad_()
        loss = next_token_loss(logits, ids, valid)
        loss.mean.backward()
        synchronize(target_device)
        if loss.tokens != 4 or logits.grad is None:
            raise AssertionError("unexpected loss denominator or missing gradient")
        excluded = torch.tensor(
            [[False, True, True, False, True], [False, False, True, True, True]], device=target_device,
        )
        if torch.count_nonzero(logits.grad[excluded]).item() or not torch.count_nonzero(logits.grad).item():
            raise AssertionError("unexpected gradient at an included or excluded position")
        return {"total": loss.total.detach().cpu(), "logits_grad": logits.grad.cpu()}

    expected = trace("cpu")
    actual = trace(device)
    metrics = difference(actual, expected)
    passed = not any(item["mismatches"] for item in metrics.values())
    emit(id="G3.2-loss-kernel", device=device, status="PASS" if passed else "FAIL", deterministic=True,
         warn_only=False, atol=ATOL, rtol=RTOL, comparisons=metrics, excluded_grad_zero=True)
    if not passed:
        raise AssertionError("deterministic loss comparison exceeded the registered tolerances")


def numeric(config, model_config, device: str) -> None:
    generator = torch.Generator().manual_seed(config.seed + 42)
    batch_size = config.microbatch * config.accumulation_steps
    raw = torch.randint(3, model_config.vocab_size, (batch_size, config.sequence_length), generator=generator)
    windows = tuple(tuple(row[:config.sequence_length - index % 7].tolist()) for index, row in enumerate(raw))
    synthetic = Corpus(windows, (), {"numeric": "fixed-adopted-config-v1"})
    cpu = Trainer(config, model_config, synthetic, "cpu")
    selected = Trainer(config, model_config, synthetic, device)
    if sum(parameter.numel() for parameter in cpu.model.parameters()) != MODEL_PARAMETER_COUNT:
        raise AssertionError("unexpected parameter count")
    expected = cpu.update(trace=True)
    actual = selected.update(trace=True)
    synchronize(device)
    if (actual["samples"], actual["step_tokens"]) != (expected["samples"], expected["step_tokens"]):
        raise AssertionError("numeric inputs differ")
    metrics = difference(actual["trace"], expected["trace"])
    wrong = {**actual["trace"], "loss": actual["trace"]["loss"] + 0.01}
    wrong["delta/token_embedding.weight"] = wrong["delta/token_embedding.weight"] + 0.01
    negative = difference(wrong, expected["trace"])
    if not all(negative[name]["mismatches"] for name in ("loss", "delta/token_embedding.weight")):
        raise AssertionError("negative control passed")
    if torch.count_nonzero(actual["trace"]["delta/token_embedding.weight"]).item() == 0:
        raise AssertionError("selected weight did not change")
    passed = not any(item["mismatches"] for item in metrics.values())
    emit(id="G3.2-adopted", device=device, status="PASS" if passed else "FAIL", atol=ATOL, rtol=RTOL,
         comparisons=metrics, negative_control="detected", step_tokens=actual["step_tokens"])
    if not passed:
        raise AssertionError("FP32 comparison exceeded the registered tolerances")


class Storage:
    def __init__(self, endpoint: Path) -> None:
        self.endpoint = endpoint

    def save(self, volume: str, payload: bytes) -> str:
        digest = exchange(self.endpoint, volume, "save", payload).decode()
        if digest != hashlib.sha256(payload).hexdigest():
            raise AssertionError("checkpoint writer digest mismatch")
        return digest

    def read(self, volume: str, name: str = "last") -> bytes:
        return exchange(self.endpoint, volume, name)

    def interrupt(self, payload: bytes) -> str:
        return exchange(self.endpoint, "resume", "interrupt", payload).decode()

    def discard_benchmark(self, digest: str) -> None:
        exchange(self.endpoint, "benchmark", "discard", digest.encode())

    def low_space(self, payload: bytes) -> str:
        return exchange(self.endpoint, "resume", "low-space", payload).decode()


def benchmark(config, model_config, corpus, device: str, storage: Storage) -> None:
    trainer = Trainer(config, model_config, corpus, device)
    gpu = device == "cuda"
    baseline = measured_resources() if gpu else None
    if gpu:
        emit(id="G3.3-resources", phase="before_warmup", **baseline)
    for _ in range(WARMUP_STEPS if gpu else 1):
        trainer.update()
    synchronize(device)
    if gpu:
        start_metrics = measured_resources(baseline)
        torch.cuda.reset_peak_memory_stats()

    start = time.monotonic()
    first_tokens, first_step = trainer.tokens, trainer.step
    next_sample = start + INTERVAL_SECONDS
    snapshots = [baseline, start_metrics] if gpu else []
    monitor_seconds = 0.0
    while True:
        trainer.update()
        now = time.monotonic()
        if gpu and now >= next_sample:
            synchronize(device)
            sample_start = time.monotonic()
            snapshot = measured_resources(baseline)
            snapshots.append(snapshot)
            monitor_seconds += time.monotonic() - sample_start
            emit(id="G3.3-resources", phase="steady", seconds=now - start,
                 steps=trainer.step - first_step, tokens=trainer.tokens - first_tokens, **snapshot)
            next_sample = now + INTERVAL_SECONDS
        if (gpu and now - start - monitor_seconds >= MEASURE_SECONDS) or (not gpu and trainer.step - first_step == 2):
            break
    synchronize(device)
    wall_seconds = time.monotonic() - start
    train_seconds = wall_seconds - monitor_seconds
    resources = {}
    if gpu:
        snapshots.append(measured_resources(baseline))
        resources = {
            "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
        }
    total_tokens = trainer.tokens - first_tokens

    eval_start = time.monotonic()
    validation = trainer.evaluate()
    synchronize(device)
    eval_seconds = time.monotonic() - eval_start
    if gpu:
        snapshots.append(measured_resources(baseline))

    save_start = time.monotonic()
    payload = trainer.dump()
    digest = storage.save("benchmark", payload)
    save_seconds = time.monotonic() - save_start
    storage.discard_benchmark(digest)
    if gpu:
        snapshots.append(measured_resources(baseline))
    emit(id="G3.3-adopted", status="PASS" if gpu else "CPU_SMOKE", device=device,
         effective_tokens=total_tokens, updates=trainer.step - first_step,
         train_seconds=train_seconds, wall_seconds=wall_seconds, monitor_seconds=monitor_seconds,
         effective_tokens_per_second=total_tokens / train_seconds, validation=validation,
         evaluation_seconds=eval_seconds, checkpoint_seconds=save_seconds,
         checkpoint_bytes=len(payload), checkpoint_sha256=digest, checkpoint_discarded=True,
         resources=snapshots, **resources)


def assert_identical(actual, expected) -> None:
    if isinstance(expected, torch.Tensor):
        torch.testing.assert_close(actual, expected, rtol=0, atol=0)
    elif isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise AssertionError("different checkpoint state keys")
        for key in expected:
            assert_identical(actual[key], expected[key])
    elif isinstance(expected, (tuple, list)):
        for value, reference in zip(actual, expected, strict=True):
            assert_identical(value, reference)
    elif actual != expected:
        raise AssertionError(f"checkpoint state differs: {actual!r} != {expected!r}")


def recovery(config, model_config, corpus, device: str, storage: Storage) -> None:
    def start() -> Trainer:
        return Trainer(config, model_config, corpus, device)

    def execute(run, save, clock, limit=4):
        history = []
        reason = run_training(run, save, history.append, lambda: False, step_limit=limit, clock=clock)
        return reason, [event["samples"] for event in history if event["event"] == "update"]

    reference = start()
    temporary_save = lambda payload: hashlib.sha256(payload).hexdigest()
    save = lambda payload: storage.save("resume", payload)
    reason, expected_order = execute(reference, temporary_save, lambda: 0)
    if reason != "step_limit":
        raise AssertionError(reason)
    expected = decode_checkpoint(reference.dump())

    partial = start()
    reason, prefix = execute(partial, save, lambda: config.max_seconds if partial.step >= 2 else 0)
    if reason != "time_limit" or partial.step != 2:
        raise AssertionError("cooperative deadline did not stop at step 2")
    read_start = time.monotonic()
    original = storage.read("resume")
    read_seconds = time.monotonic() - read_start
    original_hash = hashlib.sha256(original).hexdigest()

    candidate = start()
    candidate.restore(original)
    candidate.update()
    if storage.interrupt(candidate.dump()) != original_hash or storage.read("resume") != original:
        raise AssertionError("interrupted checkpoint replaced the last valid checkpoint")

    bad = start()
    bad.restore(original)
    hook = bad.model.token_embedding.weight.register_hook(lambda grad: torch.full_like(grad, float("nan")))
    try:
        reason, _ = execute(bad, save, lambda: 0)
    finally:
        hook.remove()
    if reason != "nonfinite" or bad.step != 2 or storage.read("resume") != original:
        raise AssertionError("nonfinite gradient did not preserve checkpoint")

    capacity = start()
    capacity.restore(original)
    reason, _ = execute(capacity, storage.low_space, lambda: 0, limit=3)
    if reason != "disk_space" or storage.read("resume") != original:
        raise AssertionError("low disk space did not preserve checkpoint")

    resumed = start()
    synchronize(device)
    restore_start = time.monotonic()
    resumed.restore(original)
    synchronize(device)
    restore_seconds = time.monotonic() - restore_start
    reason, suffix = execute(resumed, save, lambda: 0)
    if reason != "step_limit" or prefix + suffix != expected_order:
        raise AssertionError("resumed sample order differs")
    latest = storage.read("resume")
    assert_identical(decode_checkpoint(latest), expected)
    if storage.read("resume", "previous") != original:
        raise AssertionError("previous checkpoint was lost")

    identity_rejections = []
    for key in ("train", "tokenizer"):
        alternate = Corpus(corpus.train, corpus.validation, {**corpus.identity, key: "changed"})
        other = Trainer(config, model_config, alternate, device)
        try:
            other.restore(latest)
        except ValueError as error:
            if "differs" not in str(error):
                raise
            identity_rejections.append(key)
        else:
            raise AssertionError(f"changed {key} was accepted")
    synchronize(device)
    emit(id="G3.4-adopted", device=device, status="PASS", reference_steps=4, resumed_from=2,
         sample_order=expected_order, stopped_by=["time_limit", "nonfinite", "disk_space"],
         saved_before_interruption=original_hash, latest_sha256=hashlib.sha256(latest).hexdigest(),
         identity_rejections=identity_rejections, prior_checkpoint_preserved=True,
         checkpoint_read_seconds=read_seconds, checkpoint_restore_seconds=restore_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--data-info", action="store_true")
    mode.add_argument("--cpu-check", action="store_true")
    mode.add_argument("--gpu", action="store_true")
    parser.add_argument("--endpoint", type=Path)
    args = parser.parse_args()

    configure()
    with (PROJECT / "configs/pilot.json").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config, model, corpus = load_pilot(PROJECT)
        emit(id="pilot-input", fingerprints=corpus.identity, train_windows=len(corpus.train),
             validation_windows=len(corpus.validation), epoch_tokens=corpus.epoch_tokens,
             validation_tokens=sum(len(window) - 1 for window in corpus.validation))
        if args.data_info:
            return
        if args.endpoint is None or not args.endpoint.is_absolute() or args.endpoint.stat().st_mode & 0o077:
            parser.error("the check requires a private absolute endpoint directory")
        device = "cuda" if args.gpu else "cpu"
        if args.gpu:
            if nvidia_query("--query-compute-apps=pid"):
                raise RuntimeError("another GPU compute job is present")
            emit(id="GPU-preflight", **measured_resources())
            torch.cuda.init()
            if torch.cuda.device_count() != 1 or "RTX 5070 Ti" not in torch.cuda.get_device_name(0):
                raise RuntimeError("expected one RTX 5070 Ti")
        storage = Storage(args.endpoint)
        check_loss_kernel(device)
        numeric(config, model, device)
        benchmark(config, model, corpus, device, storage)
        recovery(config, model, corpus, device, storage)
        if args.gpu:
            emit(id="GPU-finish", **measured_resources())


if __name__ == "__main__":
    main()
