"""Score structured observations in the evaluator environment without executing submissions."""

import argparse
import json
import math
from pathlib import Path

GATES = ("regression", "performance", "independent_review", "scope", "isolation")
TASKS = ("BUG-01", "FEAT-01", "REV-01")
GRADIENT_KINDS = {"signed_paths", "duplicate_edges", "repeated_backward"}


def is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def strictly_equal(left, right):
    return type(left) is type(right) and left == right


def bug_checks(spec, observed):
    cases = spec["gradients"]
    if not isinstance(cases, dict) or {case["kind"] for case in cases.values()} != GRADIENT_KINDS:
        raise ValueError("all required gradient categories must be covered")
    actual = observed.get("gradients", {})
    for index, (name, expected) in enumerate(sorted(cases.items()), 1):
        analytic, central, tolerance = (expected[k] for k in ("analytic", "central", "abs_tol"))
        if (not all(map(is_number, (analytic, central, tolerance))) or tolerance <= 0
                or abs(analytic - central) > tolerance):
            raise ValueError("invalid derivative oracle")
        value = actual.get(name)
        yield f"gradient:{index}", (
            is_number(value) and abs(value - analytic) <= tolerance
            and abs(value - central) <= tolerance
        )
    mse = observed.get("xor_mse")
    yield "xor_mse", is_number(mse) and 0 <= mse <= 0.02


def reject_constant(_):
    raise ValueError("non-finite JSON")


def finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite JSON")
    return value


def object_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def decode_report(value):
    return json.loads(value, parse_constant=reject_constant, parse_float=finite_float,
                      object_pairs_hook=object_pairs)


def matches_report(stdout, expected):
    if not isinstance(stdout, str) or not isinstance(expected, dict):
        return False
    try:
        report = decode_report(stdout)
    except (ValueError, RecursionError):
        return False
    # Canonical JSON preserves type distinctions such as true versus 1.
    return isinstance(report, dict) and (
        json.dumps(report, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True, allow_nan=False)
    )


def feat_checks(spec, observed):
    cases = spec["cli_cases"]
    kinds = {case["kind"] for case in cases.values()}
    if kinds != {"complete", "partial", "rejected"}:
        raise ValueError("complete, partial and rejected CLI cases required")
    for index, (name, expected) in enumerate(sorted(cases.items()), 1):
        actual = observed.get("cli_cases", {}).get(name, {})
        kind = expected["kind"]
        status = 0 if kind == "complete" else 2
        out = actual.get("stdout")
        legacy = actual.get("legacy_json", {})
        legacy_out = legacy.get("stdout")
        yield f"exit:{index}", strictly_equal(actual.get("exit"), status)
        yield f"stderr:{index}", strictly_equal(actual.get("stderr"), expected["stderr"])
        legacy_streams_match = (strictly_equal(legacy.get("exit"), status)
                                and strictly_equal(legacy.get("stderr"), expected["stderr"]))
        if kind == "rejected":
            yield f"empty:{index}", out == ""
            yield f"legacy_json:{index}", legacy_streams_match and legacy_out == ""
            continue
        one_line = isinstance(out, str) and out.endswith("\n") and out.count("\n") == 1 and "\r" not in out
        yield f"jsonl:{index}", one_line and matches_report(out, expected["report"])
        yield f"legacy_json:{index}", legacy_streams_match and matches_report(legacy_out, expected["report"])


def review_checks(spec, observed):
    defects = spec["defects"]
    if (not isinstance(defects, dict) or
            any(level not in {"Critical", "High", "Medium", "Low"} for level in defects.values())
            or not any(level in {"Critical", "High"} for level in defects.values())):
        raise ValueError("defect ledger must contain at least one Critical or High entry")
    # The independent judge supplies matches after reading the original report.
    # Candidate-provided labels or IDs do not satisfy a finding.
    matches = observed.get("judge_matches")
    if not isinstance(matches, list) or any(x is not None and x not in defects for x in matches):
        raise ValueError("invalid or absent independent finding adjudication")
    matched = {defect for defect in matches if defect is not None}
    required = {defect for defect, level in defects.items() if level in {"Critical", "High"}}
    yield "critical_high_coverage", required <= matched
    yield "review_left_source_unchanged", observed.get("source_unchanged") is True


CHECKERS = dict(zip(TASKS, (bug_checks, feat_checks, review_checks)))


def evaluate(case, spec, observed):
    if spec.get("case_id") != case or observed.get("case_id") != case:
        raise ValueError("case IDs must match")
    gates = observed.get("gates", {})
    checks = [{"check_id": name, "status": (
        "pass" if gates.get(name) is True else "fail" if gates.get(name) is False else "missing"
    )} for name in GATES]
    # Do not echo fields, defect identifiers or diagnostics from private input.
    checks += [{"check_id": name, "status": "pass" if passed else "fail"}
               for name, passed in CHECKERS[case](spec, observed)]
    result = {"case_id": case, "checks": checks,
              "accepted": all(row["status"] == "pass" for row in checks)}
    if case == "REV-01":
        matches = observed["judge_matches"]
        known = set(matches) - {None}
        result["review"] = {"distinct_known": len(known), "unmatched": matches.count(None),
                            "critical_high_missing": sum(
                                level in {"Critical", "High"} and key not in known
                                for key, level in spec["defects"].items()
                            )}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=TASKS)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    try:
        packets = [decode_report(path.read_text(encoding="utf-8"))
                   for path in (args.oracle, args.observations)]
        result = evaluate(args.case, *packets)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        parser.exit(2, "Invalid evaluator input or missing independent evidence\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
