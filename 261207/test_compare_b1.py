from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import unittest

from compare_b1 import BASE, METRICS, ORDER, PROMPTS_PATH, compare
from evaluate import GATES
from measure import prompt_digest


TASK_CHECKS = {
    "BUG-01": ("gradient:1", "gradient:2", "gradient:3", "xor_mse"),
    "FEAT-01": ("exit:1", "exit:2", "exit:3", "stderr:1", "stderr:2", "stderr:3", "jsonl:1",
                "jsonl:2", "empty:3", "legacy_json:1", "legacy_json:2", "legacy_json:3"),
    "REV-01": ("critical_high_coverage", "review_left_source_unchanged"),
}


def quota(instant, cutoff, remaining=94):
    return {
        "observed_since_jst_inclusive": instant.isoformat(),
        "cutoff_jst_exclusive": cutoff.isoformat(),
        "paired_codex_quota": {
            "time_jst": instant.isoformat(),
            **{key: {"window_minutes": minutes, "remaining_percent": remaining,
                     "resets_at_jst": (instant + timedelta(minutes=minutes)).isoformat()}
               for key, minutes in (("primary", 300), ("secondary", 10080))},
        },
    }


def ledger():
    runs = []
    at = datetime(2026, 12, 5, tzinfo=timezone.utc)
    prompts = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    reviewer = dict(zip(METRICS, (16, 8, 4, 1, 20, 8, 1), strict=True))
    for i, (case, condition) in enumerate(ORDER):
        tokens = 100 if condition == "A" else 80
        amounts = {"input_tokens": tokens - 10, "cached_input_tokens": 30, "output_tokens": 10,
                   "reasoning_output_tokens": 3, "uncached_input_tokens": tokens - 40,
                   "total_tokens": tokens, "responses": 2}
        parent = {field: amounts[field] - reviewer[field] for field in METRICS}
        start = at + timedelta(minutes=2 * i)
        end = start + timedelta(minutes=1)
        prompt = prompts["tasks"][case] + ("\n\n" + prompts["b_suffix"] if condition == "B" else "")
        runs.append({
            "case_id": case, "condition": condition, "coverage_confirmed": True,
            "status": "completed", "permission_violations": 0,
            "quota_before": quota(start - timedelta(seconds=1), start),
            "quota_after": quota(end, end + timedelta(seconds=1)),
            "role_coverage": {key: {"state": "not_triggered" if key == "auto_review" else "observed",
                                    "evidence_sha256": "9" * 64}
                              for key in ("parent", "subagent", "auto_review")},
            "controls": {
                "surface": "local", "base_sha": BASE, "start_sha": "a" * 40,
                "fixture_sha256": "b" * 64, "evaluator_sha256": "c" * 64,
                "run_config_sha256": "e" * 64, "measurement_scope_sha256": "f" * 64,
                "environment": "same-runner", "model": "same-model", "effort": "same-effort",
            },
            "evaluation": {"case_id": case, "accepted": True,
                           "checks": [{"check_id": id_, "status": "pass"} for id_ in (*GATES, *TASK_CHECKS[case])],
                           "review": {"critical_high_missing": 0}},
            "measurement": {"total_observed": amounts.copy(), "role": {
                "parent": parent, "subagent": reviewer.copy(), "auto_review": None, "unknown": None},
                "model_effort": {"parent / same-model / same-effort": parent.copy()},
                "user_prompt_sha256": [prompt_digest(prompt)],
                "response_fingerprints": [sha256(f"{i}/{j}".encode()).hexdigest() for j in range(2)],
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
        self.assertEqual(first["observed_by_role"]["subagent"]["total_tokens"], 20)
        self.assertEqual(first["role_coverage"]["auto_review"], "not_triggered")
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
        runs[0]["quota_before"]["paired_codex_quota"]["secondary"]["remaining_percent"] = 29
        self.assertEqual(compare(runs)["reason"], "quota gate at start")

    def test_actual_prompt_and_fresh_quota_are_compulsory(self):
        runs = ledger()
        runs[1]["measurement"]["user_prompt_sha256"] = runs[0]["measurement"]["user_prompt_sha256"]
        self.assertEqual(compare(runs)["reason"], "observed prompt differs from the protocol")
        runs = ledger()
        runs[1]["quota_before"] = runs[0]["quota_before"]
        self.assertEqual(compare(runs)["reason"], "quota observation predates the previous run end")

    def test_detached_reviewer_is_counted_once_and_missing_role_holds(self):
        runs = ledger()
        run = runs[0]
        part = run["measurement"]
        reviewer = part["role"]["subagent"]
        fingerprint = part["response_fingerprints"].pop()
        part["total_observed"] = part["role"]["parent"].copy()
        part["role"]["subagent"] = None
        self.assertEqual(compare(runs)["reason"], "measurement coverage")
        run["detached_reviews"] = [{
            **part, "total_observed": reviewer, "role": {**part["role"], "parent": reviewer},
            "response_fingerprints": [fingerprint],
        }]
        self.assertEqual(compare(runs)["observed_totals"], {"A": 300, "B": 240})
        run["detached_reviews"][0]["response_fingerprints"] = part["response_fingerprints"]
        self.assertEqual(compare(runs)["reason"], "detached review interval or attribution overlaps")

    def test_unattributed_responses_and_unverified_auto_review_hold(self):
        runs = ledger()
        runs[0]["measurement"]["attribution_diagnostics"]["unlinked_responses_in_interval"] = 1
        self.assertEqual(compare(runs)["reason"], "measurement coverage")
        runs = ledger()
        runs[0]["role_coverage"]["auto_review"]["state"] = "missing"
        self.assertEqual(compare(runs)["reason"], "measurement coverage")


if __name__ == "__main__":
    unittest.main()
