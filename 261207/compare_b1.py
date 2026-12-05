"""Summarize the private B1 ledger without exporting identifiers or source evidence."""

import argparse
import json
from pathlib import Path
import re

from evaluate import GATES, decode_report
from measure import FIELDS, time, usage

BASE = "0d53354aa484e8a5f9cc17278a1829e0c3df985c"
ORDER = (("BUG-01", "A"), ("BUG-01", "B"), ("FEAT-01", "B"), ("FEAT-01", "A"),
         ("REV-01", "A"), ("REV-01", "B"))
METRICS = (*FIELDS, "uncached_input_tokens", "responses")
ROLES = ("parent", "subagent", "auto_review", "unknown")
PAIR_DIGESTS = ("fixture_sha256", "evaluator_sha256", "common_prompt_sha256")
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


def quota_observation(snapshot):
    if snapshot is None:
        return None
    stamp = time(snapshot["time_jst"])
    windows = {}
    for name, minutes in zip(WINDOWS, (300, 10080), strict=True):
        row = snapshot[name]
        remaining = row["remaining_percent"]
        reset = time(row["resets_at_jst"])
        if type(remaining) not in (int, float) or not 0 <= remaining <= 100 or (
                row["window_minutes"] != minutes or reset <= stamp):
            raise ValueError("invalid quota observation")
        windows[name] = {"remaining_percent": remaining, "resets_at_jst": reset.isoformat()}
    return {"time_jst": stamp.isoformat(), **windows}


def check_run(run):
    case, condition = run["case_id"], run["condition"]
    controls = run["controls"]
    observed = run["measurement"]
    totals, roles = observed["total_observed"], observed["role"]
    if (run["status"] != "completed" or not valid_quality(run["evaluation"], case)
            or type(run["permission_violations"]) is not int or run["permission_violations"] != 0):
        raise ValueError("quality gate")
    if (controls["surface"] != "local" or controls["base_sha"] != BASE
            or not digest(controls["start_sha"], 40)
            or not all(digest(controls[key]) for key in (*PAIR_DIGESTS, *ENV_DIGESTS))
            or not all(isinstance(controls[key], str) and controls[key].strip()
                       for key in ("environment", "model", "effort"))):
        raise ValueError("fixed controls")
    fingerprints = observed["response_fingerprints"]
    diagnostics = observed["attribution_diagnostics"]
    if (run["coverage_confirmed"] is not True or not valid_metrics(totals)
            or not isinstance(fingerprints, list) or len(set(fingerprints)) != len(fingerprints)
            or len(fingerprints) != totals["responses"] or not all(digest(f) for f in fingerprints)
            or set(roles) != set(ROLES) or roles["parent"] is None or roles["unknown"] is not None
            or diagnostics.get("conflicting_root_links", 0)
            or diagnostics.get("foreign_parent_with_selected_root", 0)):
        raise ValueError("measurement coverage")
    known_roles = [row for row in roles.values() if row is not None]
    if (not all(valid_metrics(row) for row in known_roles)
            or any(sum(row[field] for row in known_roles) != totals[field] for field in METRICS)):
        raise ValueError("measurement totals")
    expected_parent = f"parent / {controls['model']} / {controls['effort']}"
    parent_models = {key: row for key, row in observed["model_effort"].items() if key.startswith("parent / ")}
    if set(parent_models) != {expected_parent} or not valid_metrics(parent_models[expected_parent]) or any(
            parent_models[expected_parent][field] != roles["parent"][field] for field in METRICS):
        raise ValueError("observed parent model or effort differs")

    start, end = (time(observed[key]) for key in ("start_jst_inclusive", "end_jst_exclusive"))
    seconds = (end - start).total_seconds()
    if not 0 < seconds <= 720:
        raise ValueError("run duration")
    quota_before, quota_after = (quota_observation(run[key]) for key in ("quota_before", "quota_after"))
    if quota_before is None or time(quota_before["time_jst"]) > start or any(
            time(quota_before[name]["resets_at_jst"]) <= start for name in WINDOWS):
        raise ValueError("quota at start is unverified")
    if quota_after is not None and time(quota_after["time_jst"]) < end:
        raise ValueError("quota at end precedes run end")
    metrics = {key: totals[key] for key in METRICS}
    metrics["input_cache_rate"] = (totals["cached_input_tokens"] / totals["input_tokens"]
                                   if totals["input_tokens"] else None)
    return {
        "case_id": case, "condition": condition, "duration_seconds": seconds,
        "observed": metrics, "observed_by_role": {
            key: None if row is None else {field: row[field] for field in METRICS}
            for key, row in roles.items()
        },
        "quality_gates_passed": True, "contract_quota": {"before": quota_before, "after": quota_after},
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
    try:
        for row in runs:
            metrics, fingerprints, start, end = check_run(row)
            if seen & fingerprints:
                raise ValueError("overlapping observations")
            if last_end is not None and start < last_end:
                raise ValueError("overlapping run intervals")
            available = metrics["contract_quota"]["before"]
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
