"""Profile the frozen MiniLM forward path and retain the raw local evidence."""

import hashlib
import json
import os
from pathlib import Path
import resource
from statistics import median
import sys
import tempfile
import time

import torch

from p0_run import SUMMARY_LIMIT, TRACE_LIMIT, Stop

MINILM = Path(__file__).resolve().parents[2] / "261202"
sys.path.insert(0, str(MINILM / "src"))

from minilm.checkpoint import CheckpointStore
from minilm.evaluate import POLICY_SHA256, checked_bytes, initial_model, load_weights, tensor_fingerprint
from minilm.inference_bench import L3_FROZEN_SHA256, SELECTED
from minilm.model import ModelConfig

CASES = ((32, 1), (128, 4))
WARMUP = 3
TRIALS = 10
WINDOWS = 3
WINDOW_STEPS = 5
RANGE = "p0.forward"


def write_json(path, value):
    data = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(data) > SUMMARY_LIMIT:
        raise Stop("summary exceeds the per-file output limit")
    path.write_bytes(data)


def frozen_model(archive):
    policy = json.loads(checked_bytes(MINILM / "configs/l3.json", POLICY_SHA256, "L3 policy"))
    frozen = json.loads(checked_bytes(archive / "l3/l3/frozen-test.json", L3_FROZEN_SHA256, "L3 freeze"))
    entry = policy["checkpoints"][SELECTED]
    if frozen["selected"] != SELECTED or frozen["selected_checkpoint"] != entry:
        raise Stop("L3 checkpoint selection differs")
    identity = frozen["identity"]
    if sys.version.split()[0] != identity["python"] or str(torch.__version__) != identity["torch"]:
        raise Stop("expected the fixed G1 Python and PyTorch")
    inputs = identity["inputs"]
    model_settings = json.loads(checked_bytes(MINILM / "configs/l1.json", inputs["model_config"], "model"))
    pilot_settings = json.loads(checked_bytes(MINILM / "configs/pilot.json", inputs["pilot_config"], "pilot"))
    signature = {
        "config": pilot_settings, "model": model_settings["model"], "data": inputs,
        "device": "cuda", "torch": str(torch.__version__),
    }
    original = archive / "l3/checkpoints"
    if (original / "generations.json").exists():
        raise Stop("the final-review archive must contain the standalone selected checkpoint")
    weights = load_weights(CheckpointStore(original), entry, signature)
    model = initial_model(ModelConfig(**model_settings["model"]), policy["initial_seed"])
    model.load_state_dict(weights, strict=True)
    fingerprint = tensor_fingerprint(model.state_dict())
    if fingerprint != frozen["fingerprints"][SELECTED]:
        raise Stop("the loaded model does not match the frozen fingerprint")
    return model, {"checkpoint_sha256": entry["sha256"], "model_sha256": fingerprint,
                   "frozen_sha256": L3_FROZEN_SHA256, "model_config_sha256": inputs["model_config"],
                   "pilot_config_sha256": inputs["pilot_config"]}


def inputs_for(model, length, batch, device):
    ids = 4 + torch.arange(length * batch, dtype=torch.long).reshape(batch, length) % (model.config.vocab_size - 4)
    valid = torch.ones_like(ids, dtype=torch.bool)
    identity = {"token_ids": ids.tolist(), "valid": valid.tolist()}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return (ids.to(device), valid.to(device)), digest


def assert_finite(output):
    if not bool(torch.isfinite(output).all()):
        raise Stop("model produced a non-finite logit")


def timed_forward(model, inputs):
    cuda = inputs[0].is_cuda
    if cuda:
        start = torch.cuda.Event(enable_timing=True)
        end = torch.cuda.Event(enable_timing=True)
        torch.cuda.synchronize()
        start.record()
    began = time.perf_counter_ns()
    output = model(*inputs)
    if cuda:
        end.record()
        end.synchronize()
    wall_ms = (time.perf_counter_ns() - began) / 1_000_000
    assert_finite(output)
    return {"wall_ms": wall_ms, "cuda_ms": start.elapsed_time(end) if cuda else None}


def baseline(model, inputs):
    for _ in range(WARMUP):
        assert_finite(model(*inputs))
    trials = [timed_forward(model, inputs) for _ in range(TRIALS)]
    cuda = trials[0]["cuda_ms"] is not None
    return {"trials": trials, "wall_median_ms": median(row["wall_ms"] for row in trials),
            "cuda_median_ms": median(row["cuda_ms"] for row in trials) if cuda else None}


def summarize_trace(path):
    if not 0 < path.stat().st_size <= TRACE_LIMIT:
        raise Stop("trace size outside the per-file output limit")
    events = json.loads(path.read_text())["traceEvents"]
    # Kineto can also emit GPU annotations with the same name as the CPU ranges.
    forward = sum(
        event.get("cat") == "user_annotation" and event.get("name") == RANGE and event.get("ph") == "X"
        for event in events
    )
    kernels = sum(event.get("cat") == "kernel" and event.get("ph") == "X" for event in events)
    if forward != WINDOW_STEPS:
        raise Stop(f"expected {WINDOW_STEPS} CPU forward ranges in the trace, found {forward}")
    return {"file": path.name, "forward_ranges": forward, "gpu_kernel_events": kernels}


def capture(model, inputs, path):
    cuda = inputs[0].is_cuda
    activities = [torch.profiler.ProfilerActivity.CPU]
    if cuda:
        activities.append(torch.profiler.ProfilerActivity.CUDA)
        torch.cuda.synchronize()
    outputs = []
    with torch.profiler.profile(activities=activities, record_shapes=False,
                                with_stack=False, profile_memory=False) as profile:
        for _ in range(WINDOW_STEPS):
            with torch.profiler.record_function(RANGE):
                outputs.append(model(*inputs))
        if cuda:
            torch.cuda.synchronize()
    for output in outputs:
        assert_finite(output)
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    export_limit = TRACE_LIMIT if soft == resource.RLIM_INFINITY else min(soft, TRACE_LIMIT)
    resource.setrlimit(resource.RLIMIT_FSIZE, (export_limit, hard))
    try:
        profile.export_chrome_trace(str(path))
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))

    trace = summarize_trace(path)
    rows = sorted(profile.key_averages(), key=lambda row: row.self_device_time_total, reverse=True)
    trace["operators"] = [
        {"name": row.key, "calls": row.count, "self_device_us": row.self_device_time_total,
         "self_cpu_us": row.self_cpu_time_total}
        for row in rows if row.key.startswith("aten::")
    ]
    return trace


def wait_for_gate(output, uuid):
    candidates = torch.cuda.device_count()
    if candidates != 1:
        raise Stop("expected exactly one visible CUDA device")
    properties = torch.cuda.get_device_properties(0)
    if (properties.major, properties.minor) != (12, 0):
        raise Stop("CUDA compute capability differs from the approved GPU")
    if str(properties.uuid).lower().removeprefix("gpu-") != uuid.lower().removeprefix("gpu-"):
        raise Stop("the CUDA device does not match the monitored GPU")
    context = torch.empty(1, dtype=torch.float32, device="cuda:0")
    torch.cuda.synchronize()
    (output / "cuda-ready").touch(mode=0o600, exist_ok=False)
    deadline = time.monotonic() + 5
    while not (output / "start-forward").exists():
        if time.monotonic() >= deadline:
            raise Stop("GPU process inventory did not authorize forward measurement")
        time.sleep(0.05)
    del context


@torch.inference_mode()
def profile_model(model, output, device, metadata):
    model.eval().to(device)
    cases = {}
    for length, batch in CASES:
        label = f"{length}x{batch}"
        inputs, digest = inputs_for(model, length, batch, device)
        measurement = {"fixture_sha256": digest, **baseline(model, inputs)}
        write_json(output / f"baseline-{label}.json", measurement)
        cases[label] = (inputs, measurement)

    profiler_available = device == "cpu" or torch.profiler.ProfilerActivity.CUDA in torch.profiler.supported_activities()
    trace_samples = []
    for label, (inputs, _) in cases.items():
        if not profiler_available:
            break
        for index in range(WINDOWS):
            trace_samples.append(capture(model, inputs, output / f"trace-{label}-{index + 1}.json"))
    observed = len(trace_samples) == len(CASES) * WINDOWS and all(row["gpu_kernel_events"] for row in trace_samples)

    result = {
        **metadata, "torch": str(torch.__version__), "python": sys.version.split()[0],
        "cuda_runtime": torch.version.cuda, "device": device, "dtype": "float32",
        "warmup_per_case": WARMUP, "trials_per_case": TRIALS,
        "windows_per_case": WINDOWS, "forward_per_window": WINDOW_STEPS,
        "baseline": {label: result for label, (_, result) in cases.items()},
        "trace_status": "gpu_events_observed" if observed else "gpu_events_unavailable",
        "trace_samples": trace_samples,
        "allocated_peak_bytes": torch.cuda.max_memory_allocated() if device != "cpu" else None,
        "reserved_peak_bytes": torch.cuda.max_memory_reserved() if device != "cpu" else None,
    }
    write_json(output / "summary.json", result)
    return result


def main():
    if len(sys.argv) != 4:
        return 2
    archive, output, uuid = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    tempfile.tempdir = os.environ["TMPDIR"]
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    model, metadata = frozen_model(archive)
    torch.backends.fp32_precision = "ieee"
    torch.backends.cuda.matmul.fp32_precision = "ieee"
    with torch.autocast("cuda", enabled=False):
        wait_for_gate(output, uuid)
        profile_model(model, output, "cuda:0", metadata)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
