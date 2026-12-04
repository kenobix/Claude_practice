"""Launch a fresh, bounded L2 pilot using the GPU-rechecked training core."""

import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import pickle
import shutil
import signal
import stat
import subprocess
import sys
import time

BOOT = float(os.environ.get("MINILM_SLOT_START", time.monotonic()))

import torch

from minilm.checkpoint import CapacityError, CheckpointStore, FREE_FLOOR, MAX_CHECKPOINT, exchange
from minilm.train import MODEL_PARAMETER_COUNT, NonFinite, Trainer, configure, decode_checkpoint, load_pilot


PROJECT = Path(__file__).resolve().parents[2]
RECHECK_SHA256 = "15b2fdf5648cb993f8cd9f8069b3156a613d7685e10286a70fd37c8a6fd1e149"
ACTIVE_SHA256 = "9b5e19d6fc862ce71fc6721d7497d2d4eefd81316afb7676f4b0c1199d142d45"
VOLUME = "production"
DISK_RESERVE = 4 * MAX_CHECKPOINT
WORK_SECONDS = 165
SAMPLE_SECONDS = 1
NVIDIA_SMI = "/usr/lib/wsl/lib/nvidia-smi"


class ResourceStop(RuntimeError):
    """An environmental limit requires abandoning unsaved progress."""


def emit(event: dict) -> None:
    print(json.dumps(event, allow_nan=False, sort_keys=True), flush=True)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def verify_core(project: Path) -> None:
    manifest = (project / "configs/l2-gpu-recheck.sha256").read_bytes()
    if digest(manifest) != RECHECK_SHA256:
        raise ValueError("GPU-rechecked manifest SHA-256 differs")
    active = (project / "configs/l2-active.sha256").read_bytes()
    if digest(active) != ACTIVE_SHA256:
        raise ValueError("L2 active manifest SHA-256 differs")
    for line in active.decode().splitlines():
        expected, relative = line.split("  ", 1)
        if digest((project / relative).read_bytes()) != expected:
            raise ValueError(f"L2 active file SHA-256 differs: {relative}")


def checked_inputs(config_path: Path):
    if config_path.resolve() != PROJECT / "configs/pilot.json":
        raise ValueError("expected the GPU-rechecked configs/pilot.json")
    verify_core(PROJECT)
    if sys.version_info[:3] != (3, 12, 3) or str(torch.__version__) != "2.15.0+cu132":
        raise ValueError("expected the fixed G1 Python and PyTorch")
    settings = load_pilot(PROJECT)
    config, _, corpus = settings
    emit({"event": "inputs", "fingerprints": corpus.identity, "recheck_sha256": RECHECK_SHA256,
          "active_sha256": ACTIVE_SHA256, "python": sys.version.split()[0], "torch": str(torch.__version__),
          "train_windows": len(corpus.train), "epoch_tokens": corpus.epoch_tokens,
          "validation_windows": len(corpus.validation), "seed": config.seed})
    return settings


def check_endpoint(endpoint: Path) -> None:
    if (not endpoint.is_absolute() or endpoint != endpoint.resolve()
            or endpoint.parent != Path("/tmp") or not endpoint.name.startswith("claude-practice-261202-l2-pilot-")
            or not endpoint.is_dir() or endpoint.stat().st_uid != os.getuid()
            or stat.S_IMODE(endpoint.stat().st_mode) != 0o700):
        raise ValueError("expected a private L2 pilot directory directly under /tmp")


def disk_free(endpoint: Path, reserve: int) -> dict:
    windows = Path("/mnt/c")
    if not windows.is_mount():
        raise CapacityError("the Windows volume /mnt/c is not mounted")
    values = {name: shutil.disk_usage(path).free for name, path in (
        ("wsl_free_bytes", endpoint), ("windows_free_bytes", windows),
    )}
    if min(values.values()) < FREE_FLOOR + reserve:
        raise CapacityError(f"checkpoint disk floor would be crossed: {values}")
    return values


def nvidia_query(field: str) -> list[str]:
    return subprocess.check_output(
        [NVIDIA_SMI, field, "--format=csv,noheader,nounits"], timeout=2, text=True,
    ).strip().splitlines()


def resource_snapshot(endpoint: Path) -> dict:
    rows = nvidia_query("--query-gpu=memory.total,memory.used,temperature.gpu,power.draw,power.limit")
    if len(rows) != 1:
        raise ValueError("expected resource telemetry for one GPU")
    total, used, temp, watts, limit = map(float, rows[0].split(","))
    if (not all(math.isfinite(value) for value in (total, used, temp, watts, limit))
            or not 0 <= used <= total or total <= 0 or watts < 0 or limit <= 0):
        raise ValueError("invalid or unavailable GPU telemetry")
    host = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, value = line.split(":", 1)
        if name in ("MemAvailable", "SwapTotal", "SwapFree"):
            host[name] = int(value.split()[0])
    return {"total_mib": total, "used_mib": used, "temperature_c": temp,
            "power_w": watts, "power_limit_w": limit, "available_kib": host["MemAvailable"],
            "swap_used_kib": host["SwapTotal"] - host["SwapFree"], **disk_free(endpoint, MAX_CHECKPOINT)}


def resource_limit(state: dict, baseline_swap: int) -> str | None:
    if state["used_mib"] * 100 >= 85 * state["total_mib"]:
        return "vram_limit"
    if state["available_kib"] < 3 * 1024**2:
        return "memory_limit"
    if state["temperature_c"] >= 80:
        return "temperature_limit"
    if state["power_w"] > state["power_limit_w"]:
        return "power_limit"
    if state["swap_used_kib"] != baseline_swap:
        return "swap_changed"
    return None


class ResourceMonitor:
    def __init__(self, endpoint: Path) -> None:
        self.endpoint = endpoint
        self.baseline_swap = None
        self.next_sample = 0.0

    def check(self, *, force: bool = False) -> None:
        if not force and time.monotonic() < self.next_sample:
            return
        try:
            state = resource_snapshot(self.endpoint)
        except CapacityError as error:
            emit({"event": "capacity_error", "detail": str(error)})
            raise
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            emit({"event": "monitor_error", "detail": str(error)})
            raise ResourceStop("telemetry_error") from error
        self.next_sample = time.monotonic() + SAMPLE_SECONDS
        if self.baseline_swap is None:
            self.baseline_swap = state["swap_used_kib"]
        reason = resource_limit(state, self.baseline_swap)
        emit({"event": "resources", "elapsed_seconds": time.monotonic() - BOOT, "limit": reason, **state})
        if reason:
            raise ResourceStop(reason)


class TimedTrainer(Trainer):
    def __init__(self, *args) -> None:
        super().__init__(*args)
        self.update_seconds = 0.0

    def update(self, *args, **kwargs):
        start = time.monotonic()
        event = super().update(*args, **kwargs)
        if event is not None:
            self.update_seconds += time.monotonic() - start
        return event

    def evaluate(self) -> dict:
        start = time.monotonic()
        result = super().evaluate()
        try:
            perplexity = math.exp(result["mean_loss"])
        except OverflowError as error:
            raise NonFinite("non-finite validation perplexity") from error
        return {**result, "perplexity": perplexity,
                "evaluation_seconds": time.monotonic() - start, "split": "validation"}


def train(trainer: TimedTrainer, endpoint: Path, monitor: ResourceMonitor,
          received_signal, clock=time.monotonic) -> int:
    from minilm.train import run_training

    last_saved = None
    stop_reason = None

    def stop_requested() -> bool:
        nonlocal stop_reason
        monitor.check()
        if clock() >= BOOT + WORK_SECONDS:
            stop_reason = "slot_limit"
        elif received_signal():
            stop_reason = "signal"
        return stop_reason is not None

    def save(payload: bytes) -> str:
        nonlocal last_saved
        monitor.check()
        start = clock()
        stored = exchange(endpoint, VOLUME, "save", payload).decode()
        if stored != digest(payload):
            raise RuntimeError("checkpoint writer digest mismatch")
        last_saved = {"step": trainer.step, "tokens": trainer.tokens, "bytes": len(payload),
                      "sha256": stored, "transfer_and_save_seconds": clock() - start}
        return stored

    def report(event: dict) -> None:
        if event["event"] != "stop":
            emit({**event, "elapsed_seconds": clock() - BOOT,
                  **(last_saved if event["event"] == "checkpoint" else {})})

    # Both clocks start before the launcher waits for the log FIFO.
    trainer.deadline = BOOT + trainer.config.max_seconds
    try:
        reason = run_training(trainer, save, report, stop_requested, clock=clock)
        if reason == "signal":
            reason = stop_reason or reason
    except ResourceStop as error:
        reason = str(error)
    except (OSError, RuntimeError) as error:
        emit({"event": "training_error", "detail": str(error)})
        reason = "training_error"

    elapsed = clock() - BOOT
    if reason in ("slot_limit", "time_limit"):
        status = 124
    elif reason == "signal":
        status = 128 + received_signal()
    else:
        status = 0 if reason == "token_limit" else 1
    emit({"event": "stop", "reason": reason, "exit_code": status, "step": trainer.step,
          "tokens": trainer.tokens, "completed_epochs": trainer.epoch, "epoch_offset": trainer.offset,
          "update_seconds": trainer.update_seconds, "elapsed_seconds": elapsed,
          "effective_tokens_per_second": trainer.tokens / trainer.update_seconds if trainer.update_seconds else None,
          "last_confirmed_save": last_saved, "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
          "peak_reserved_bytes": torch.cuda.max_memory_reserved()})
    return status


def run_gpu(endpoint: Path, settings) -> int:
    caught = 0

    def handle_signal(signum, _frame) -> None:
        nonlocal caught
        caught = signum

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    config, model, corpus = settings
    with (PROJECT / "configs/pilot.json").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if nvidia_query("--query-compute-apps=pid"):
            raise ValueError("another GPU compute job is present")
        monitor = ResourceMonitor(endpoint)
        disk_free(endpoint, DISK_RESERVE)
        monitor.check(force=True)
        exchange(endpoint, VOLUME, "start")
        if caught or time.monotonic() >= BOOT + WORK_SECONDS:
            raise ResourceStop("startup_limit")
        configure()
        torch.cuda.init()
        if torch.cuda.device_count() != 1 or "RTX 5070 Ti" not in torch.cuda.get_device_name(0):
            raise ValueError("expected one RTX 5070 Ti")
        trainer = TimedTrainer(config, model, corpus, "cuda")
        if sum(parameter.numel() for parameter in trainer.model.parameters()) != MODEL_PARAMETER_COUNT:
            raise ValueError("unexpected parameter count")
        emit({"event": "fresh_start", "device": torch.cuda.get_device_name(0),
              "step": trainer.step, "tokens": trainer.tokens, "optimizer_states": len(trainer.optimizer.state),
              "parameters": MODEL_PARAMETER_COUNT, "slot_seconds": 180, "work_seconds": WORK_SECONDS,
              "model_dtype": str(trainer.model.token_embedding.weight.dtype)})
        monitor.check(force=True)
        return train(trainer, endpoint, monitor, lambda: caught)


def writer(endpoint: Path) -> None:
    disk_free(endpoint, DISK_RESERVE)
    store = CheckpointStore(endpoint / VOLUME)
    store.root.mkdir(mode=0o700)
    for name in ("request.fifo", "response.fifo", "run.fifo"):
        os.mkfifo(endpoint / name, 0o600)
    emit({"event": "writer_ready"})
    started = False
    while True:
        try:
            with (endpoint / "request.fifo").open("rb") as stream:
                header = stream.readline(4096)
                if not header:
                    continue
                volume, operation, size = json.loads(header)
                if volume != VOLUME or type(size) is not int or not 0 <= size <= MAX_CHECKPOINT:
                    raise ValueError("request outside the production checkpoint scope")
                payload = stream.read(size)
                if len(payload) != size or stream.read(1):
                    raise ValueError("incomplete or oversized request")
            if operation == "start" and not started and not payload:
                started = True
                reply = b"ok\n"
            elif operation == "save" and started and payload:
                saved = store.save(payload)
                emit({"event": "writer_saved", "sha256": saved, "bytes": size})
                reply = b"ok\n" + saved.encode()
            else:
                raise ValueError("invalid production checkpoint operation")
        except CapacityError as error:
            reply = b"capacity\n" + str(error).encode()
        except (OSError, ValueError, RuntimeError, EOFError, pickle.UnpicklingError) as error:
            reply = b"error\n" + str(error).encode()
        try:
            with (endpoint / "response.fifo").open("wb") as stream:
                stream.write(reply)
        except BrokenPipeError:
            emit({"event": "writer_client_disconnected"})


def verify_saved(endpoint: Path, settings) -> None:
    trainer = Trainer(*settings, "cpu")
    # Check the original CUDA signature while mapping the training objects to CPU.
    trainer.signature["device"] = "cuda"
    for name in ("last", "previous"):
        start = time.monotonic()
        try:
            payload = CheckpointStore(endpoint / VOLUME).read(name)
        except FileNotFoundError:
            if name == "last":
                raise
            emit({"event": "cpu_restore", "generation": name, "status": "absent"})
            break
        cuda_rng = decode_checkpoint(payload)["cuda_rng"]
        if not isinstance(cuda_rng, torch.Tensor) or cuda_rng.dtype != torch.uint8 or not cuda_rng.numel():
            raise ValueError("checkpoint CUDA RNG state is missing or invalid")
        trainer.restore(payload)
        emit({"event": "cpu_restore", "generation": name, "step": trainer.step,
              "tokens": trainer.tokens, "bytes": len(payload), "sha256": digest(payload),
              "seconds": time.monotonic() - start})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PROJECT / "configs/pilot.json")
    parser.add_argument("--endpoint", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--writer", action="store_true")
    mode.add_argument("--gpu", action="store_true")
    mode.add_argument("--verify-checkpoint", action="store_true")
    args = parser.parse_args()
    try:
        check_endpoint(args.endpoint)
        if args.writer:
            writer(args.endpoint)
            return 0
        settings = checked_inputs(args.config)
        if args.preflight:
            configure()
            trainer = Trainer(*settings, "cpu")
            emit({"event": "preflight", **disk_free(args.endpoint, DISK_RESERVE),
                  "parameters": sum(parameter.numel() for parameter in trainer.model.parameters()),
                  "seed": trainer.config.seed, "step": trainer.step, "tokens": trainer.tokens,
                  "optimizer_states": len(trainer.optimizer.state)})
        elif args.verify_checkpoint:
            verify_saved(args.endpoint, settings)
        else:
            return run_gpu(args.endpoint, settings)
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        emit({"event": "failed", "reason": str(error), "exit_code": 1})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
