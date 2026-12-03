"""Synthetic IDs only. The GPU process sends checkpoint bytes to the standard shell."""
import argparse
import csv
from dataclasses import dataclass
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import torch
from torch import nn

from checkpoint_store import exchange


SEED = 261203
VOCAB = 128
WIDTH = 64
BATCH = 16
CONTEXT = 128
FP32 = (1e-5, 1e-4)
BF16 = (1e-5, 1.6e-2)
SMART_LIMIT = 0.85
NVSMI = "/usr/lib/wsl/lib/nvidia-smi"


def event(endpoint, **fields):
    message = json.dumps(fields, sort_keys=True, allow_nan=False).encode()
    exchange(endpoint, "event", payload=message)
    print(message.decode(), flush=True)


def configure():
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.backends.fp32_precision = "ieee"
    torch.backends.cuda.matmul.fp32_precision = "ieee"
    torch.backends.cudnn.fp32_precision = "ieee"
    torch.backends.cuda.matmul.allow_bf16_reduced_precision_reduction = False


class Pilot(nn.Module):
    def __init__(self, vocab, width):
        super().__init__()
        self.embedding = nn.Embedding(vocab, width)
        self.projection = nn.Linear(width, vocab)

    def forward(self, ids):
        return self.projection(self.embedding(ids))


def numeric_pass(device, dtype):
    model = Pilot(8, 8)
    with torch.no_grad():
        for p in model.parameters():
            p.copy_((torch.arange(p.numel()).reshape(p.shape) % 4 + 3) / 32)
    model.to(device)
    optimizer = torch.optim.SGD(model.parameters(), lr=0.0625)
    ids = torch.tensor([[0, 2, 4], [1, 3, 7]], device=device)
    mask = torch.tensor([[True, True, False], [True, True, False]], device=device)
    teachers = -((ids.unsqueeze(-1) + torch.arange(8, device=device)) % 8) / 32
    initial = {name: p.detach().clone() for name, p in model.named_parameters()}
    with torch.autocast(device, dtype=torch.bfloat16, enabled=dtype == "bf16"):
        logits = model(ids)
    loss = (logits.float()[mask] - teachers[mask]).square().mean()
    loss.backward()
    deltas = {}
    results = {"logits": logits.detach().float().cpu(), "loss": loss.detach().cpu()}
    for name, p in model.named_parameters():
        assert p.grad is not None and p.grad.shape == p.shape, name
        results[f"{name}:grad"] = p.grad.cpu().clone()
    optimizer.step()
    for name, p in model.named_parameters():
        results[f"{name}:weight"] = p.detach().cpu()
        deltas[name] = (p.detach() - initial[name]).cpu()
        results[f"{name}:delta"] = deltas[name]
    assert torch.count_nonzero(deltas["embedding.weight"]) > 0
    assert torch.count_nonzero(deltas["projection.weight"]) > 0
    return results


def compare(actual, reference, tolerance):
    atol, rtol = tolerance
    assert actual.keys() == reference.keys()
    report = {}
    for name, target in reference.items():
        observed = actual[name]
        assert observed.shape == target.shape and observed.dtype == target.dtype, name
        assert torch.isfinite(target).all() and torch.isfinite(observed).all(), name
        error = (observed - target).abs()
        report[name] = {
            "atol": atol, "rtol": rtol, "max_abs": error.max().item(),
            "mismatches": int((error > atol + rtol * target.abs()).sum()),
        }
    return report


def accepted(report):
    return all(item["mismatches"] == 0 for item in report.values())


def inventory(endpoint):
    output = subprocess.check_output([NVSMI], text=True, timeout=8)
    print(output, flush=True)
    processes = subprocess.check_output(
        [NVSMI, "--query-compute-apps=pid", "--format=csv,noheader,nounits"],
        text=True, timeout=8,
    )
    if processes.strip():
        raise RuntimeError("another GPU compute job is present")
    wsl_version = subprocess.check_output(
        ["/mnt/c/Windows/system32/wsl.exe", "--version"], timeout=10,
    ).decode("utf-16-le").strip()
    assert torch.__version__ == "2.15.0+cu132" and torch.version.cuda == "13.2"
    torch.cuda.init()
    properties = torch.cuda.get_device_properties(0)
    capability = torch.cuda.get_device_capability(0)
    arch = torch.cuda.get_arch_list()
    assert torch.cuda.device_count() == 1 and "RTX 5070 Ti" in properties.name
    assert f"sm_{capability[0]}{capability[1]}" in arch, arch
    free_gib = {}
    for path in ("/mnt/c", endpoint):
        fs = os.statvfs(path)
        free_gib[path] = round(fs.f_bavail * fs.f_frsize / (1024 ** 3), 2)
    assert min(free_gib.values()) >= 50, free_gib
    event(
        endpoint, stage="G3.1", result="PASS", nvidia_smi=output, wsl_version=wsl_version,
        python=sys.version.split()[0], torch=torch.__version__, source=torch.version.git_version,
        cuda=torch.version.cuda, device=properties.name, capability=capability, arch=arch,
        bf16_native=torch.cuda.is_bf16_supported(including_emulation=False), free_gib=free_gib,
    )


def metrics(endpoint, stage, baseline_swap=None):
    columns = "memory.total,memory.used,temperature.gpu,power.draw,power.limit"
    output = subprocess.check_output(
        [NVSMI, f"--query-gpu={columns}", "--format=csv,noheader,nounits"],
        text=True, timeout=8,
    )
    rows = list(csv.reader(output.splitlines(), skipinitialspace=True))
    assert len(rows) == 1, rows
    total, used, thermal, watts, cap = rows[0]
    host = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            host[key] = int(value.split()[0])
    swap = host["SwapTotal"] - host["SwapFree"]
    state = {
        "total_mib": int(total), "used_mib": int(used), "temperature_c": float(thermal),
        "power_w": None if watts.startswith("[") else float(watts),
        "power_limit_w": None if cap.startswith("[") else float(cap),
        "available_kib": host["MemAvailable"], "swap_used_kib": swap,
    }
    event(endpoint, stage=stage, **state)
    assert state["used_mib"] < state["total_mib"] * SMART_LIMIT, "VRAM limit"
    assert state["temperature_c"] < 80, "temperature stop"
    assert state["power_w"] is None or state["power_limit_w"] is None or (
        state["power_w"] <= state["power_limit_w"]
    ), "power stop"
    assert state["available_kib"] >= 3 * 1024 * 1024, "host memory stop"
    assert baseline_swap is None or swap == baseline_swap, "swap usage changed"
    return state


@dataclass
class Run:
    device: str
    dtype: str
    model: nn.Module
    optimizer: torch.optim.Optimizer
    lr_schedule: object
    sampler: torch.Generator
    index: int = 0

    @classmethod
    def start(cls, device, dtype):
        torch.manual_seed(SEED)
        if device == "cuda":
            torch.cuda.manual_seed_all(SEED)
        model = Pilot(VOCAB, WIDTH).to(device)
        optimizer = torch.optim.SGD(model.parameters(), lr=0.04, momentum=0.9)
        schedule = torch.optim.lr_scheduler.ExponentialLR(optimizer, gamma=0.99995)
        sampler = torch.Generator(device="cpu").manual_seed(SEED + 1)
        return cls(device, dtype, model, optimizer, schedule, sampler)

    def step(self, trace=False):
        sample = torch.randint(VOCAB, (BATCH, CONTEXT + 1), generator=self.sampler)
        tokens = sample.to(self.device)
        self.optimizer.zero_grad(set_to_none=True)
        with torch.autocast(self.device, dtype=torch.bfloat16, enabled=self.dtype == "bf16"):
            logits = self.model(tokens[:, :-1])
        loss = nn.functional.cross_entropy(logits.float().flatten(0, 1), tokens[:, 1:].flatten())
        loss.backward()
        checks = [torch.isfinite(loss)]
        checks.extend(torch.isfinite(p.grad).all() for p in self.model.parameters())
        assert torch.stack(checks).all().item(), "non-finite loss or gradient"
        self.optimizer.step()
        self.lr_schedule.step()
        self.index += 1
        if trace:
            return hashlib.sha256(sample.numpy().tobytes()).hexdigest()

    def dump(self):
        state = {
            "index": self.index, "model": self.model.state_dict(),
            "optimizer": self.optimizer.state_dict(), "scheduler": self.lr_schedule.state_dict(),
            "sampler": self.sampler.get_state(), "cpu_rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state() if self.device == "cuda" else None,
            "fixture": [SEED, VOCAB, WIDTH, BATCH, CONTEXT, self.dtype],
        }
        memory = io.BytesIO()
        torch.save(state, memory)
        return memory.getvalue()

    def restore(self, payload):
        state = torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)
        assert state["fixture"] == [SEED, VOCAB, WIDTH, BATCH, CONTEXT, self.dtype]
        self.index = state["index"]
        self.model.load_state_dict(state["model"])
        self.optimizer.load_state_dict(state["optimizer"])
        self.lr_schedule.load_state_dict(state["scheduler"])
        self.sampler.set_state(state["sampler"])
        torch.set_rng_state(state["cpu_rng"])
        if self.device == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])


def save_verified(endpoint, name, run):
    payload = run.dump()
    digest = exchange(endpoint, "save", name, payload).decode()
    assert digest == hashlib.sha256(payload).hexdigest()
    assert exchange(endpoint, "read", name) == payload
    assert torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)["index"] == run.index
    return digest, len(payload)


def identical(actual, expected):
    if isinstance(expected, torch.Tensor):
        torch.testing.assert_close(actual, expected, rtol=0, atol=0)
    elif isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            identical(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected, strict=True):
            identical(a, b)
    else:
        assert actual == expected


def checkpoint(endpoint, phase, device, dtype):
    run = Run.start(device, dtype)
    if phase == "prepare":
        # Freeze an uninterrupted N=6 control and split the restart run at step 2.
        reference_order = [run.step(trace=True) for _ in range(6)]
        digest, _ = save_verified(endpoint, "reference", run)
        event(endpoint, stage="G3.4", phase="control", sample_order=reference_order, hash=digest)
        run = Run.start(device, dtype)
        start = time.monotonic()
        limit = 0.02
        completed = [run.step(trace=True), run.step(trace=True)]
        # Hold the second update boundary until the short deadline expires.
        time.sleep(max(0, start + limit - time.monotonic()))
        assert time.monotonic() >= start + limit
        assert completed == reference_order[:run.index]
        digest, _ = save_verified(endpoint, "draft", run)
        exchange(endpoint, "publish", "draft")
        event(endpoint, stage="G3.4", phase="cooperative", reason="time_limit",
              limit_seconds=limit, elapsed_s=time.monotonic() - start,
              index=run.index, hash=digest)
        return
    original = exchange(endpoint, "read", "last")
    run.restore(original)
    if phase == "interrupt":
        run.step()
        digest, _ = save_verified(endpoint, "draft", run)
        event(endpoint, stage="G3.4", phase="before_replace", index=run.index, draft=digest,
              last=hashlib.sha256(original).hexdigest())
        os.kill(os.getpid(), signal.SIGKILL)
    assert phase == "resume"
    draft = exchange(endpoint, "read", "draft")
    run.restore(draft)
    interrupted_order = run.index
    run.restore(original)
    assert interrupted_order == run.index + 1
    restart_index = run.index
    reference = exchange(endpoint, "read", "reference")
    want = torch.load(io.BytesIO(reference), map_location="cpu", weights_only=True)
    reference_sampler = torch.Generator(device="cpu").manual_seed(SEED + 1)
    order = [hashlib.sha256(torch.randint(
        VOCAB, (BATCH, CONTEXT + 1), generator=reference_sampler,
    ).numpy().tobytes()).hexdigest() for _ in range(want["index"])]
    after_resume = [run.step(trace=True) for _ in range(run.index, want["index"])]
    assert after_resume == order[restart_index:]
    got = torch.load(io.BytesIO(run.dump()), map_location="cpu", weights_only=True)
    identical(got, want)
    assert exchange(endpoint, "read", "last") == original
    interrupted_hash = hashlib.sha256(draft).hexdigest()
    exchange(endpoint, "discard", "draft", interrupted_hash.encode())
    last_hash, _ = save_verified(endpoint, "draft", run)
    exchange(endpoint, "publish", "draft")
    assert exchange(endpoint, "read", "previous") == original
    assert hashlib.sha256(exchange(endpoint, "read", "last")).hexdigest() == last_hash
    event(endpoint, stage="G3.4", result="PASS", resumed_from=restart_index,
          index=run.index, preserved=hashlib.sha256(original).hexdigest(),
          discarded=interrupted_hash, final=last_hash, sample_order=after_resume)


def measure(endpoint, dtype, seconds):
    run = Run.start("cuda", dtype)
    for _ in range(20):
        run.step()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    initial = metrics(endpoint, "G3.3-monitor")
    high = initial["used_mib"]
    start = time.monotonic()
    next_sample = start + 15
    steps = 0
    while time.monotonic() - start < seconds:
        run.step()
        steps += 1
        if time.monotonic() >= next_sample:
            state = metrics(endpoint, "G3.3-monitor", initial["swap_used_kib"])
            high = max(high, state["used_mib"])
            next_sample += 15
            event(endpoint, stage="G3.3-interval", steps=steps, elapsed_s=time.monotonic() - start)
    torch.cuda.synchronize()
    elapsed = time.monotonic() - start
    final = metrics(endpoint, "G3.3-monitor", initial["swap_used_kib"])
    high = max(high, final["used_mib"])
    save_start = time.monotonic()
    digest, size = save_verified(endpoint, "draft", run)

    exchange(endpoint, "publish", "draft")
    save_seconds = time.monotonic() - save_start
    eval_start = time.monotonic()
    eval_sampler = torch.Generator(device="cpu").manual_seed(SEED + 2)
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16, enabled=dtype == "bf16"):
        for _ in range(20):
            sample = torch.randint(VOCAB, (BATCH, CONTEXT + 1), generator=eval_sampler).cuda()
            logits = run.model(sample[:, :-1])
            loss = nn.functional.cross_entropy(logits.float().flatten(0, 1), sample[:, 1:].flatten())
            assert torch.isfinite(loss).item(), "non-finite eval loss"
    torch.cuda.synchronize()
    eval_seconds = time.monotonic() - eval_start
    # The benchmark checkpoint belongs to a separate store from the restart test.
    tokens = BATCH * CONTEXT * steps
    event(
        endpoint, stage="G3.3", result="PASS", dtype=dtype,
        parameters=sum(p.numel() for p in run.model.parameters()), context=CONTEXT,
        batch=BATCH, effective_batch=BATCH, warmup_steps=20, steps=steps, seconds=elapsed,
        tokens=tokens, tokens_s=tokens / elapsed, max_device_mib=high,
        peak_allocated_bytes=torch.cuda.max_memory_allocated(),
        peak_reserved_bytes=torch.cuda.max_memory_reserved(),
        save_seconds=save_seconds, checkpoint_bytes=size, checkpoint_hash=digest,
        eval_steps=20, eval_tokens=20 * BATCH * CONTEXT, eval_seconds=eval_seconds,
        projected_one_million_s=1_000_000 / (tokens / elapsed) + save_seconds + eval_seconds,
    )


def phase(args):
    configure()
    if args.phase == "numeric":
        assert args.device == "cuda"
        inventory(args.endpoint)
        cpu = numeric_pass("cpu", "fp32")
        negative = {**cpu, "loss": cpu["loss"] + 0.01}
        assert not accepted(compare(negative, cpu, FP32))
        assert not accepted(compare(negative, cpu, BF16))
        gpu = numeric_pass("cuda", "fp32")
        report = compare(gpu, cpu, FP32)
        event(args.endpoint, stage="G3.2", dtype="fp32", result="PASS" if accepted(report) else "FAIL",
              comparisons=report, negative_detected=True, tf32=False)
        assert accepted(report)
        if torch.cuda.is_bf16_supported(including_emulation=False):
            bf = compare(numeric_pass("cuda", "bf16"), gpu, BF16)
            event(args.endpoint, stage="G3.2", dtype="bf16", result="PASS" if accepted(bf) else "FAIL",
                  comparisons=bf, negative_detected=True, tf32=False)
            if accepted(bf):
                return
        raise SystemExit(3)
    if args.phase == "measure":
        measure(args.endpoint, args.dtype, args.seconds)
        return
    checkpoint(args.endpoint, args.phase, args.device, args.dtype)


def suite(args):
    start = time.monotonic()
    fixture = Path(__file__).absolute()
    bench_endpoint = str(Path(args.endpoint) / "bench")
    with open(Path(args.endpoint) / "worker.lock", "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def run(stage, endpoint, dtype, limit):
            budget = min(limit, 3600 - (time.monotonic() - start))
            return subprocess.run(
                [sys.executable, str(fixture), stage, endpoint, "--dtype", dtype,
                 "--device", args.device, "--seconds", str(args.seconds)],
                timeout=budget, check=False,
            ).returncode

        numeric = run("numeric", args.endpoint, "fp32", 75) if args.device == "cuda" else 3
        assert numeric in {0, 3}, "GPU inventory or FP32 failed"
        dtype = "bf16" if numeric == 0 else "fp32"
        if args.device == "cuda":
            assert run("measure", bench_endpoint, dtype, args.seconds + 70) == 0
        assert run("prepare", args.endpoint, dtype, 45) == 0
        assert run("interrupt", args.endpoint, dtype, 45) == -signal.SIGKILL
        event(args.endpoint, stage="G3.4", phase="interrupted", return_code=-signal.SIGKILL)
        assert run("resume", args.endpoint, dtype, 45) == 0
        event(args.endpoint, stage="worker", result="PASS", dtype=dtype, seconds=time.monotonic() - start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["numeric", "measure", "prepare", "interrupt", "resume", "suite"])
    parser.add_argument("endpoint")
    parser.add_argument("--dtype", choices=["fp32", "bf16"], default="fp32")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    parser.add_argument("--seconds", type=int, choices=range(300, 901), default=300, metavar="300..900")
    options = parser.parse_args()
    if options.phase == "suite":
        suite(options)
    else:
        phase(options)
