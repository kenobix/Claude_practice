"""Compare L1 FP32 forward and backward on CPU and one GPU using synthetic IDs."""

import argparse
from copy import deepcopy
import fcntl
import json
from pathlib import Path
import subprocess

import torch

from minilm.model import DecoderLM, ModelConfig, next_token_loss


CONFIG = Path(__file__).resolve().parents[1] / "configs/l1.json"
NVIDIA_SMI = "/usr/lib/wsl/lib/nvidia-smi"
ATOL, RTOL = 1e-5, 1e-4
BATCH, LENGTH = 3, 32


def nvidia_query(query: str) -> list[str]:
    output = subprocess.check_output(
        [NVIDIA_SMI, query, "--format=csv,noheader,nounits"], timeout=8, text=True,
    )
    return output.strip().splitlines()


def resource_snapshot() -> dict:
    rows = nvidia_query("--query-gpu=memory.total,memory.used,temperature.gpu")
    if len(rows) != 1:
        raise RuntimeError("expected one GPU")
    total, used, temperature = (int(value) for value in rows[0].split(","))
    host = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            host[key] = int(value.split()[0])
    snapshot = {
        "total_mib": total, "used_mib": used, "temperature_c": temperature,
        "available_kib": host["MemAvailable"], "swap_used_kib": host["SwapTotal"] - host["SwapFree"],
    }
    if used >= 0.85 * total or temperature >= 80 or host["MemAvailable"] < 3 * 1024 * 1024:
        raise RuntimeError(f"resource limit reached: {snapshot}")
    return snapshot


def run_case(model: DecoderLM, ids: torch.Tensor, valid: torch.Tensor, device: str) -> tuple[dict, int]:
    model = model.to(device).eval()
    ids, valid = ids.to(device), valid.to(device)
    logits = model(ids, valid)
    loss = next_token_loss(logits, ids, valid)
    loss.mean.backward()
    if device == "cuda":
        torch.cuda.synchronize()
    outputs = {"logits": logits.detach().cpu(), "mean_loss": loss.mean.detach().cpu()}
    for name, parameter in model.named_parameters():
        if parameter.grad is None:
            raise RuntimeError(f"missing gradient: {name}")
        outputs[f"grad.{name}"] = parameter.grad.detach().cpu()
    return outputs, loss.tokens


def compare(actual: dict, expected: dict) -> dict[str, float]:
    if actual.keys() != expected.keys():
        raise ValueError("different outputs in FP32 comparison")
    maxima = {}
    for name, target in expected.items():
        observed = actual[name]
        if not torch.isfinite(target).all() or not torch.isfinite(observed).all():
            raise ValueError(f"nonfinite result: {name}")
        torch.testing.assert_close(observed, target, atol=ATOL, rtol=RTOL, msg=lambda message: f"{name}\n{message}")
        maxima[name] = (observed - target).abs().max().item()
    return maxima


def check(settings: dict, device: str) -> dict:
    if settings["dtype"] != "float32":
        raise ValueError("L1 comparison requires the fixed FP32 config")
    torch.backends.fp32_precision = "ieee"
    torch.backends.cuda.matmul.fp32_precision = "ieee"
    torch.backends.cudnn.fp32_precision = "ieee"

    config = ModelConfig(**settings["model"])
    torch.manual_seed(settings["seed"])
    model = DecoderLM(config)
    ids = torch.randint(3, config.vocab_size, (BATCH, LENGTH))
    valid = torch.ones_like(ids, dtype=torch.bool)
    valid[1, 23:] = False
    valid[2, :4] = False
    ids = ids.masked_fill(~valid, 0)
    expected, cpu_tokens = run_case(deepcopy(model), ids, valid, "cpu")
    before = None
    if device == "cuda":
        if nvidia_query("--query-compute-apps=pid"):
            raise RuntimeError("another GPU compute job is present")
        before = resource_snapshot()
        print(json.dumps({"stage": "preflight", **before}, sort_keys=True), flush=True)
        torch.cuda.init()
        if torch.cuda.device_count() != 1 or "RTX 5070 Ti" not in torch.cuda.get_device_name(0):
            raise RuntimeError("expected one RTX 5070 Ti")
        torch.cuda.reset_peak_memory_stats()
    actual, tokens = run_case(model, ids, valid, device)
    if tokens != cpu_tokens or tokens != 80:
        raise ValueError(f"unexpected next-token count: CPU={cpu_tokens}, {device}={tokens}")
    resources = {}
    if device == "cuda":
        after = resource_snapshot()
        if after["swap_used_kib"] != before["swap_used_kib"]:
            raise RuntimeError(f"swap usage changed: {before} -> {after}")
        resources = {
            "after": after,
            "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
            "gpu": torch.cuda.get_device_name(0),
        }

    maxima = compare(actual, expected)
    # The same comparator must reject a deliberately wrong, finite result.
    perturbed = {**actual, "mean_loss": actual["mean_loss"] + 0.01}
    try:
        compare(perturbed, expected)
    except AssertionError:
        pass
    else:
        raise RuntimeError("FP32 comparison missed the negative control")

    return {
        "id": "L1-GPU-FP32" if device == "cuda" else "L1-GPU-HARNESS-CPU",
        "device": device, "status": "PASS", "valid_targets": tokens,
        "torch": str(torch.__version__), "cuda_build": torch.version.cuda,
        "atol": ATOL, "rtol": RTOL, "max_abs_by_tensor": maxima,
        "negative_control": "detected", **resources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu-smoke", action="store_true", help="test the comparison path without CUDA")
    args = parser.parse_args()
    with CONFIG.open("rb") as config:
        # Serialize runs using this worktree's fixed config without writing a lock file.
        fcntl.flock(config, fcntl.LOCK_EX | fcntl.LOCK_NB)
        report = check(json.load(config), "cpu" if args.cpu_smoke else "cuda")
    print(json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
