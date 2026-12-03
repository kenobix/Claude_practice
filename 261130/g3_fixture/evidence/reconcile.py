"""Cross-check the summary against raw events and fixture artifacts."""
import hashlib
import json
import math
from pathlib import Path
import sys


root = Path(sys.argv[1])
fixture = Path(sys.argv[2])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def one(records, **expected):
    matched = [event for event in records if all(event.get(k) == v for k, v in expected.items())]
    assert len(matched) == 1, (expected, len(matched))
    return matched[0]


for line in (root / "FIXTURE-SHA256SUMS").read_text().splitlines():
    expected, file = line.split("  ", maxsplit=1)
    assert digest(fixture / file) == expected, file

gpu = events(root / "events.jsonl")
bench = events(root / "bench/events.jsonl")
env = one(gpu, stage="G3.1", result="PASS")
assert env["capability"] == [12, 0] and "sm_120" in env["arch"]
assert env["torch"] == "2.15.0+cu132" and env["cuda"] == "13.2" and env["bf16_native"]

numbers = {}
for dtype, rtol in (("fp32", 0.0001), ("bf16", 0.016)):
    comparison = one(gpu, stage="G3.2", result="PASS", dtype=dtype)
    assert comparison["negative_detected"] and not comparison["tf32"]
    values = list(comparison["comparisons"].values())
    assert len(values) == 11 and all(item["atol"] == 0.00001 and item["rtol"] == rtol for item in values)
    assert all(item["mismatches"] == 0 for item in values)
    numbers[dtype] = max(item["max_abs"] for item in values)

result = one(bench, stage="G3.3", result="PASS")
monitor = [item for item in bench if item["stage"] == "G3.3-monitor"]
samples = [item for item in bench if item["stage"] == "G3.3-interval"]
assert 300 <= result["seconds"] <= 315 and len(samples) >= 19
assert all(a["steps"] < b["steps"] and a["elapsed_s"] < b["elapsed_s"] for a, b in zip(samples, samples[1:]))
assert all(event["used_mib"] < 0.85 * event["total_mib"] and event["temperature_c"] < 80 for event in monitor)
assert all(event["available_kib"] >= 3 * 1024 * 1024 for event in monitor)
assert len({event["swap_used_kib"] for event in monitor}) == 1
assert result["max_device_mib"] == max(event["used_mib"] for event in monitor)
assert result["tokens"] == result["steps"] * result["batch"] * result["context"]
assert math.isclose(result["tokens_s"], result["tokens"] / result["seconds"])
assert result["dtype"] == "bf16" and result["effective_batch"] == result["batch"]
assert digest(root / "bench/last.pt") == result["checkpoint_hash"]
assert (root / "bench/last.pt").stat().st_size == result["checkpoint_bytes"]

control = one(gpu, stage="G3.4", phase="control")
stop = one(gpu, stage="G3.4", phase="cooperative")
draft = one(gpu, stage="G3.4", phase="before_replace")
exit_status = one(gpu, stage="G3.4", phase="interrupted")
resume = one(gpu, stage="G3.4", result="PASS")
assert resume["resumed_from"] == stop["index"] == 2 and stop["elapsed_s"] >= stop["limit_seconds"]
assert draft["index"] == 3 and exit_status["return_code"] == -9
assert draft["last"] == resume["preserved"] == stop["hash"] == digest(root / "previous.pt")
assert resume["discarded"] == draft["draft"] and not (root / "draft.pt").exists()
assert resume["index"] == 6 and resume["sample_order"] == control["sample_order"][stop["index"]:]
assert resume["final"] == control["hash"] == digest(root / "last.pt") == digest(root / "reference.pt")
worker = one(gpu, stage="worker", result="PASS")
assert worker["dtype"] == result["dtype"] and result["seconds"] < worker["seconds"] < 3600

estimate = 1_000_000 / result["tokens_s"] + result["save_seconds"] + result["eval_seconds"]
assert math.isclose(estimate, result["projected_one_million_s"])
print(json.dumps({
    "status": "PASS",
    "console": {"native_bf16": env["bf16_native"], "arch": env["arch"], "free_gib": env["free_gib"]},
    "numeric_max_abs": numbers,
    "bench": result,
    "max_temperature_c": max(event["temperature_c"] for event in monitor),
    "max_power_w": max((event["power_w"] for event in monitor if event["power_w"] is not None), default=None),
    "min_available_kib": min(event["available_kib"] for event in monitor),
    "swap_used_kib": monitor[0]["swap_used_kib"],
    "samples": len(monitor),
    "suite_seconds": worker["seconds"],
    "checkpoint_control_hash": control["hash"],
    "checkpoint_previous_hash": stop["hash"],
    "one_million_proxy_seconds": estimate,
}, ensure_ascii=False, indent=2, sort_keys=True))
