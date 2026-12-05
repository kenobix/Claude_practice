"""Summarize the private B1 ledger without exporting identifiers or source evidence."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from evaluate import GATES, decode_report
from measure import FIELDS, prompt_digest, time, usage

BASE = "0d53354aa484e8a5f9cc17278a1829e0c3df985c"
ORDER = (("BUG-01", "A"), ("BUG-01", "B"), ("FEAT-01", "B"), ("FEAT-01", "A"),
         ("REV-01", "A"), ("REV-01", "B"))
METRICS = (*FIELDS, "uncached_input_tokens", "responses")
ROLES = ("parent", "subagent", "auto_review", "unknown")
PAIR_DIGESTS = ("fixture_sha256", "evaluator_sha256")
PROMPTS_PATH = Path(__file__).with_name("b1-prompts.json")
ENV_DIGESTS = ("run_config_sha256", "measurement_scope_sha256")
WINDOWS = ("primary", "secondary")


def digest(value, length=64):
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None


def valid_metrics(row):
    amount = usage(row)
    return (amount is not None and row["uncached_input_tokens"] == amount[-1]
            and type(row["uncached_input_tokens"]) is int
            and type(row["responses"]) is int and row["responses"] > 0)


def valid_quality(report, case):
    if report["case_id"] != case or report.get("accepted") is not True:
        return False
    checks = report["checks"]
    ids = {row["check_id"] for row in checks}
    if len(ids) != len(checks) or not set(GATES) < ids or any(row["status"] != "pass" for row in checks):
        return False
    if case == "BUG-01":
        return "xor_mse" in ids and sum(key.startswith("gradient:") for key in ids) >= 3
    if case == "FEAT-01":
        minimum = {"exit:": 3, "stderr:": 3, "jsonl:": 2, "empty:": 1, "legacy_json:": 3}
        return all(sum(key.startswith(prefix) for key in ids) >= n for prefix, n in minimum.items())
    if case == "REV-01":
        missing = report["review"]["critical_high_missing"]
        return ({"critical_high_coverage", "review_left_source_unchanged"} <= ids
                and type(missing) is int and missing == 0)
    return False


def quota_observation(receipt):
    if receipt is None:
        return None
    snapshot = receipt["paired_codex_quota"]
    since = time(receipt["observed_since_jst_inclusive"])
    cutoff = time(receipt["cutoff_jst_exclusive"])
    stamp = time(snapshot["time_jst"])
    if not since <= stamp < cutoff:
        raise ValueError("invalid quota observation window")
    windows = {}
    for name, minutes in zip(WINDOWS, (300, 10080), strict=True):
        row = snapshot[name]
        remaining = row["remaining_percent"]
        reset = time(row["resets_at_jst"])
        if type(remaining) not in (int, float) or not 0 <= remaining <= 100 or (
                row["window_minutes"] != minutes or reset <= stamp):
            raise ValueError("invalid quota observation")
        windows[name] = {"remaining_percent": remaining, "resets_at_jst": reset.isoformat()}
    return {"time_jst": stamp.isoformat(), "observed_since_jst": since.isoformat(),
            "cutoff_jst_exclusive": cutoff.isoformat(), **windows}


def read_part(observed):
    totals, roles = observed["total_observed"], observed["role"]
    fingerprints = observed["response_fingerprints"]
    diagnostics = observed["attribution_diagnostics"]
    if (not valid_metrics(totals) or not isinstance(fingerprints, list)
            or len(set(fingerprints)) != len(fingerprints)
            or len(fingerprints) != totals["responses"] or not all(digest(f) for f in fingerprints)
            or set(roles) != set(ROLES) or roles["parent"] is None or roles["unknown"] is not None
            or any(diagnostics.values())):
        raise ValueError("measurement coverage")
    known_roles = [row for row in roles.values() if row is not None]
    if (not all(valid_metrics(row) for row in known_roles)
            or any(sum(row[field] for row in known_roles) != totals[field] for field in METRICS)):
        raise ValueError("measurement totals")
    return roles, set(fingerprints)


def combine_parts(observed, start, end, detached):
    if not isinstance(detached, list):
        raise ValueError("invalid detached review list")
    primary_roles, fingerprints = read_part(observed)
    combined = {key: Counter({field: row[field] for field in METRICS}) if row is not None else Counter()
                for key, row in primary_roles.items()}
    for part in detached:
        part_start, part_end = (time(part[k]) for k in ("start_jst_inclusive", "end_jst_exclusive"))
        part_roles, part_fingerprints = read_part(part)
        if not start <= part_start < part_end <= end or fingerprints & part_fingerprints:
            raise ValueError("detached review interval or attribution overlaps")
        fingerprints.update(part_fingerprints)
        for key, row in part_roles.items():
            if row is not None:
                combined["subagent" if key == "parent" else key].update({field: row[field] for field in METRICS})
    return {key: dict(row) or None for key, row in combined.items()}, fingerprints


def check_run(run, prompts):
    case, condition = run["case_id"], run["condition"]
    controls = run["controls"]
    observed = run["measurement"]
    if (run["status"] != "completed" or not valid_quality(run["evaluation"], case)
            or type(run["permission_violations"]) is not int or run["permission_violations"] != 0):
        raise ValueError("quality gate")
    if (controls["surface"] != "local" or controls["base_sha"] != BASE
            or not digest(controls["start_sha"], 40)
            or not all(digest(controls[key]) for key in (*PAIR_DIGESTS, *ENV_DIGESTS))
            or not all(isinstance(controls[key], str) and controls[key].strip()
                       for key in ("environment", "model", "effort"))):
        raise ValueError("fixed controls")
    expected = prompts["tasks"][case]
    if condition == "B":
        expected += "\n\n" + prompts["b_suffix"]
    if observed["user_prompt_sha256"] != [prompt_digest(expected)]:
        raise ValueError("observed prompt differs from the protocol")

    start, end = (time(observed[key]) for key in ("start_jst_inclusive", "end_jst_exclusive"))
    seconds = (end - start).total_seconds()
    if not 0 < seconds <= 720:
        raise ValueError("run duration")
    roles, fingerprints = combine_parts(observed, start, end, run.get("detached_reviews", []))
    coverage = run["role_coverage"]
    if (run["coverage_confirmed"] is not True or roles["subagent"] is None
            or set(coverage) != {"parent", "subagent", "auto_review"}
            or any(details["state"] != ("observed" if roles[key] is not None else "not_triggered")
                   or not digest(details["evidence_sha256"]) for key, details in coverage.items())):
        raise ValueError("measurement coverage")
    expected_parent = f"parent / {controls['model']} / {controls['effort']}"
    parent_models = {key: row for key, row in observed["model_effort"].items() if key.startswith("parent / ")}
    if set(parent_models) != {expected_parent} or not valid_metrics(parent_models[expected_parent]) or any(
            parent_models[expected_parent][field] != roles["parent"][field] for field in METRICS):
        raise ValueError("observed parent model or effort differs")

    quota_before, quota_after = (quota_observation(run[key]) for key in ("quota_before", "quota_after"))
    if quota_before is None or time(quota_before["cutoff_jst_exclusive"]) > start or any(
            time(quota_before[name]["resets_at_jst"]) <= start for name in WINDOWS):
        raise ValueError("quota at start is unverified")
    if quota_after is not None and time(quota_after["time_jst"]) < end:
        raise ValueError("quota at end precedes run end")
    metrics = {field: sum(row[field] for row in roles.values() if row is not None) for field in METRICS}
    metrics["input_cache_rate"] = (metrics["cached_input_tokens"] / metrics["input_tokens"]
                                   if metrics["input_tokens"] else None)
    return {
        "case_id": case, "condition": condition, "duration_seconds": seconds,
        "observed": metrics, "observed_by_role": {
            key: None if row is None else {field: row[field] for field in METRICS}
            for key, row in roles.items()
        },
        "quality_gates_passed": True, "contract_quota": {"before": quota_before, "after": quota_after},
        "role_coverage": {key: details["state"] for key, details in coverage.items()},
    }, set(fingerprints), start, end


def compare(runs):
    if not isinstance(runs, list) or len(runs) > len(ORDER):
        raise ValueError("invalid run ledger length")
    if tuple((row["case_id"], row["condition"]) for row in runs) != ORDER[:len(runs)]:
        raise ValueError("run order or identities differ from the protocol")
    if len(runs) < len(ORDER):
        return {"status": "hold", "reason": "incomplete", "runs_recorded": len(runs)}

    seen = set()
    measurements = []
    last_end = None
    prompts = decode_report(PROMPTS_PATH.read_text(encoding="utf-8"))
    try:
        for row in runs:
            metrics, fingerprints, start, end = check_run(row, prompts)
            if seen & fingerprints:
                raise ValueError("overlapping observations")
            if last_end is not None and start < last_end:
                raise ValueError("overlapping run intervals")
            available = metrics["contract_quota"]["before"]
            if last_end is not None and time(available["observed_since_jst"]) < last_end:
                raise ValueError("quota observation predates the previous run end")
            if any(available[key]["remaining_percent"] <= 10 or (
                    last_end is None and available[key]["remaining_percent"] < 30) for key in WINDOWS):
                raise ValueError("quota gate at start")
            last_end = end
            seen.update(fingerprints)
            measurements.append(metrics)
        environment = tuple(runs[0]["controls"][key] for key in
                            ("environment", "model", "effort", *ENV_DIGESTS))
        for first, second in zip(runs[::2], runs[1::2], strict=True):
            if first["controls"] != second["controls"]:
                raise ValueError("A/B controls differ")
            if tuple(first["controls"][key] for key in
                     ("environment", "model", "effort", *ENV_DIGESTS)) != environment:
                raise ValueError("run environments differ")
    except ValueError as error:
        return {"status": "hold", "reason": str(error), "runs_recorded": len(runs)}

    sums = {condition: sum(run["observed"]["total_tokens"] for run in measurements
                          if run["condition"] == condition) for condition in ("A", "B")}
    if sums["A"] == 0:
        return {"status": "hold", "reason": "zero A denominator", "runs_recorded": len(runs)}
    pairs = {}
    for first, second in zip(measurements[::2], measurements[1::2], strict=True):
        tokens = {m["condition"]: m["observed"]["total_tokens"] for m in (first, second)}
        if tokens["A"] == 0:
            return {"status": "hold", "reason": "zero A denominator", "runs_recorded": len(runs)}
        pairs[first["case_id"]] = {**tokens, "reduction_fraction": 1 - tokens["B"] / tokens["A"]}
    return {
        "status": "target_met" if 5 * sums["B"] <= 4 * sums["A"] else "target_not_met",
        "runs_recorded": len(runs), "observed_totals": sums, "reduction_fraction": 1 - sums["B"] / sums["A"],
        "comparison_scope": "pilot_only", "pairs": pairs, "runs": measurements,
        "contract_usage_from_tokens": None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    try:
        result = compare(decode_report(args.ledger.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        parser.exit(2, "Invalid private B1 ledger\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["status"] == "hold" else 0


if __name__ == "__main__":
    raise SystemExit(main())
