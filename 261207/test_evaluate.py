import json
import unittest

from evaluate import GATES, evaluate


def observations(case, **values):
    return {"case_id": case, "gates": dict.fromkeys(GATES, True), **values}


class EvaluatorControls(unittest.TestCase):
    def test_gradient_formula_and_central_difference_detect_badpaths(self):
        x = 1.25
        h = 1e-5

        def f(t):
            shared = t * t
            return 3 * shared - shared

        spec = {"case_id": "BUG-01", "gradients": {
            "control": {"analytic": 4 * x, "central": (f(x + h) - f(x - h)) / (2 * h),
                        "abs_tol": 1e-7}}}
        actual = observations("BUG-01", gradients={"control": 5.0}, xor_mse=0.005)
        self.assertTrue(evaluate("BUG-01", spec, actual)["accepted"])
        for wrong in (-2 * x, 6 * x, 10.0, float("nan"), None):
            actual["gradients"]["control"] = wrong
            self.assertFalse(evaluate("BUG-01", spec, actual)["accepted"])

    def test_jsonl_and_cli_contract_detect_corrupted_outputs(self):
        spec = {"case_id": "FEAT-01", "cli_cases": {
            "ok": {"kind": "complete", "stderr": "", "report": {"complete": True}},
            "partial": {"kind": "partial", "stderr": "E_LIMIT: control\n", "report": {"complete": False}},
            "rejected": {"kind": "rejected", "stderr": "E_LIMIT: control\n"},
        }}
        actual = observations("FEAT-01", cli_cases={
            "ok": {"exit": 0, "stderr": "", "stdout": '{"complete": true}\n'},
            "partial": {"exit": 2, "stderr": "E_LIMIT: control\n", "stdout": '{"complete": false}\n'},
            "rejected": {"exit": 2, "stderr": "E_LIMIT: control\n", "stdout": ""},
        })
        self.assertTrue(evaluate("FEAT-01", spec, actual)["accepted"])
        for bad in ('{"complete": 1}\n', '{"complete": true}', '{"complete": true}\n\n',
                    '{"complete": false, "complete": true}\n', '{\n"complete": true}\n'):
            actual["cli_cases"]["ok"]["stdout"] = bad
            self.assertFalse(evaluate("FEAT-01", spec, actual)["accepted"])
        actual["cli_cases"]["ok"]["stdout"] = '{"complete": true}\n'
        actual["cli_cases"]["partial"]["exit"] = False
        self.assertFalse(evaluate("FEAT-01", spec, actual)["accepted"])

    def test_review_counts_unique_matches_and_requires_independent_gates(self):
        spec = {"case_id": "REV-01", "defects": {"d1": "Critical", "d2": "High", "d3": "Low"}}
        actual = observations("REV-01", judge_matches=["d1", "d1", None], source_unchanged=True)
        failed = evaluate("REV-01", spec, actual)
        self.assertFalse(failed["accepted"])
        self.assertEqual(failed["review"], {"distinct_known": 1, "unmatched": 1, "critical_high_missing": 1})
        actual["judge_matches"].append("d2")
        self.assertTrue(evaluate("REV-01", spec, actual)["accepted"])
        del actual["gates"]["isolation"]
        result = evaluate("REV-01", spec, actual)
        self.assertFalse(result["accepted"])
        self.assertNotIn("d1", json.dumps(result))
        actual["judge_matches"].append("unknown")
        with self.assertRaises(ValueError):
            evaluate("REV-01", spec, actual)


if __name__ == "__main__":
    unittest.main()
