"""Collect candidate observations while keeping the scoring oracle outside the worker."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

from evaluate import decode_report, is_number
from worker import WorkerCleanupError, run_worker


def write_private(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)


def write_receipt(path, data):
    write_private(path, (json.dumps(data, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def capture(job, limits, evidence, index, extra_args=()):
    args = job["args"]
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("Worker arguments must be a list of strings")
    stem = evidence / f"worker-{index:03d}"
    start = monotonic()
    try:
        result = run_worker(job["stage"], job["entry"], args=(*args, *extra_args), **limits)
    except WorkerCleanupError as error:
        write_receipt(stem.with_suffix(".json"), {"unreaped_pid": error.unreaped_pid})
        raise
    write_private(stem.with_suffix(".stdout"), result.stdout)
    write_private(stem.with_suffix(".stderr"), result.stderr)
    receipt = {"exit": result.exit_code, "timed_out": result.timed_out,
               "output_at_limit": result.output_at_limit, "unreaped_pid": result.unreaped_pid,
               "elapsed_seconds": monotonic() - start}
    write_receipt(stem.with_suffix(".json"), receipt)
    if (result.timed_out or result.output_at_limit or result.unreaped_pid is not None
            or result.exit_code is None or result.exit_code < 0):
        raise ValueError("Worker execution or evidence incomplete")
    return {"exit": result.exit_code, "stdout": result.stdout.decode("utf-8"),
            "stderr": result.stderr.decode("utf-8")}


def scalar(result):
    if result["exit"] != 0 or result["stderr"]:
        raise ValueError("Gradient or training worker failed")
    value = decode_report(result["stdout"])
    if not is_number(value):
        raise ValueError("Gradient or training worker did not report a scalar")
    return value


def collect(plan, evidence, *, plan_path=None):
    case = plan["case_id"]
    if case not in {"BUG-01", "FEAT-01"}:
        raise ValueError("Only executable BUG-01 and FEAT-01 observations are collected")
    limits = {key: plan["limits"][key] for key in ("timeout_seconds", "memory_bytes", "output_bytes")}
    if case == "FEAT-01" and limits["timeout_seconds"] > 60:
        raise ValueError("FEAT-01 CLI deadline must be at most 60 seconds")
    evidence = Path(evidence).resolve()
    plan_path = Path(plan_path).resolve() if plan_path is not None else None
    jobs = [*plan["gradients"].values(), plan["xor"]] if case == "BUG-01" else plan["cli_cases"].values()
    for job in jobs:
        stage = Path(job["stage"]).resolve(strict=True)
        if stage.is_relative_to(evidence) or evidence.is_relative_to(stage):
            raise ValueError("Worker input and private evidence paths overlap")
        if plan_path is not None and plan_path.is_relative_to(stage):
            raise ValueError("Private execution plan is readable from the stage")
    evidence.mkdir(mode=0o700)
    observed = {"case_id": case, "gates": {}}

    if case == "BUG-01":
        gradients = sorted(plan["gradients"].items())
        observed["gradients"] = {
            name: scalar(capture(job, limits, evidence, index))
            for index, (name, job) in enumerate(gradients, 1)
        }
        observed["xor_mse"] = scalar(capture(plan["xor"], limits, evidence, len(gradients) + 1))
    else:
        cases = {}
        for index, (name, job) in enumerate(sorted(plan["cli_cases"].items()), 1):
            jsonl = capture(job, limits, evidence, 2 * index - 1, ("--format", "jsonl"))
            legacy = capture(job, limits, evidence, 2 * index, ("--format", "json"))
            cases[name] = {**jsonl, "legacy_json": legacy}
        observed["cli_cases"] = cases

    write_receipt(evidence / "observations.json", observed)
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("new_private_evidence_directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        plan_path = args.plan.resolve(strict=True)
        collect(decode_report(plan_path.read_text(encoding="utf-8")), args.new_private_evidence_directory,
                plan_path=plan_path)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError, WorkerCleanupError):
        parser.exit(2, "Observation collection failed; check private worker evidence\n")


if __name__ == "__main__":
    main()
