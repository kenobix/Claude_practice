from datetime import datetime, timedelta, timezone
from hashlib import sha256
import unittest

from compare_b1 import BASE, ORDER, compare
from evaluate import GATES


TASK_CHECKS = {
    "BUG-01": ("gradient:1", "gradient:2", "gradient:3", "xor_mse"),
    "FEAT-01": ("exit:1", "exit:2", "exit:3", "stderr:1", "stderr:2", "stderr:3", "jsonl:1",
                "jsonl:2", "empty:3", "legacy_json:1", "legacy_json:2", "legacy_json:3"),
    "REV-01": ("critical_high_coverage", "review_left_source_unchanged"),
}


def quota(instant, remaining=94):
    return {
        "time_jst": instant.isoformat(),
        **{key: {"window_minutes": minutes, "remaining_percent": remaining,
                 "resets_at_jst": (instant + timedelta(minutes=minutes)).isoformat()}
           for key, minutes in (("primary", 300), ("secondary", 10080))},
    }


def ledger():
    runs = []
    at = datetime(2026, 12, 5, tzinfo=timezone.utc)
    for i, (case, condition) in enumerate(ORDER):
        tokens = 100 if condition == "A" else 80
        amounts = {"input_tokens": tokens - 10, "cached_input_tokens": 30, "output_tokens": 10,
                   "reasoning_output_tokens": 3, "uncached_input_tokens": tokens - 40,
                   "total_tokens": tokens, "responses": 1}
        start = at + timedelta(minutes=2 * i)
        end = start + timedelta(minutes=1)
        runs.append({
            "case_id": case, "condition": condition, "coverage_confirmed": True,
            "status": "completed", "permission_violations": 0,
            "quota_before": quota(start), "quota_after": quota(end),
            "controls": {
                "surface": "local", "base_sha": BASE, "start_sha": "a" * 40,
                "fixture_sha256": "b" * 64, "evaluator_sha256": "c" * 64, "common_prompt_sha256": "d" * 64,
                "run_config_sha256": "e" * 64, "measurement_scope_sha256": "f" * 64,
                "environment": "same-runner", "model": "same-model", "effort": "same-effort",
            },
            "evaluation": {"case_id": case, "accepted": True,
                           "checks": [{"check_id": id_, "status": "pass"} for id_ in (*GATES, *TASK_CHECKS[case])],
                           "review": {"critical_high_missing": 0}},
            "measurement": {"total_observed": amounts.copy(), "role": {
                "parent": amounts.copy(), "subagent": None, "auto_review": None, "unknown": None},
                "model_effort": {"parent / same-model / same-effort": amounts.copy()},
                "response_fingerprints": [sha256(str(i).encode()).hexdigest()],
                "start_jst_inclusive": start.isoformat(), "end_jst_exclusive": end.isoformat(),
                "attribution_diagnostics": {}},
        })
    return runs


class CompareTests(unittest.TestCase):
    def test_twenty_percent_threshold_and_separate_observations(self):
        result = compare(ledger())
        self.assertEqual(result["status"], "target_met")
        self.assertEqual(result["observed_totals"], {"A": 300, "B": 240})
        self.assertAlmostEqual(result["reduction_fraction"], 0.2)
        first = result["runs"][0]
        self.assertIsNone(first["observed_by_role"]["auto_review"])
        self.assertEqual(first["observed"]["reasoning_output_tokens"], 3)
        self.assertEqual(first["contract_quota"]["before"]["primary"]["remaining_percent"], 94)
        self.assertIsNone(result["contract_usage_from_tokens"])

    def test_incomplete_coverage_and_duplicate_response_hold(self):
        runs = ledger()
        self.assertEqual(compare(runs[:-1])["reason"], "incomplete")
        runs[1]["coverage_confirmed"] = False
        self.assertEqual(compare(runs)["reason"], "measurement coverage")
        runs[1]["coverage_confirmed"] = True
        runs[1]["measurement"]["response_fingerprints"] = runs[0]["measurement"]["response_fingerprints"]
        self.assertEqual(compare(runs)["reason"], "overlapping observations")

    def test_cloud_changed_model_bad_quality_and_exhausted_quota_hold(self):
        runs = ledger()
        runs[1]["controls"]["surface"] = "cloud"
        self.assertEqual(compare(runs)["reason"], "fixed controls")
        runs = ledger()
        runs[1]["controls"]["environment"] = "another-runner"
        self.assertEqual(compare(runs)["reason"], "A/B controls differ")
        runs = ledger()
        runs[1]["controls"]["model"] = "another-model"
        self.assertEqual(compare(runs)["reason"], "observed parent model or effort differs")
        runs = ledger()
        runs[-1]["evaluation"]["review"]["critical_high_missing"] = 1
        self.assertEqual(compare(runs)["reason"], "quality gate")
        runs = ledger()
        runs[0]["quota_before"]["secondary"]["remaining_percent"] = 29
        self.assertEqual(compare(runs)["reason"], "quota gate at start")


if __name__ == "__main__":
    unittest.main()
