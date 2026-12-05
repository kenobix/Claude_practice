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

        def oracle(kind, func, derivative):
            return {"kind": kind, "analytic": derivative, "abs_tol": 1e-7,
                    "central": (func(x + h) - func(x - h)) / (2 * h)}

        spec = {"case_id": "BUG-01", "gradients": {
            "signed": oracle("signed_paths", f, 4 * x),
            "duplicate": oracle("duplicate_edges", lambda t: t * t, 2 * x),
            "second": oracle("repeated_backward", lambda t: 3 * t, 3),
        }}
        actual = observations("BUG-01", gradients={"signed": 5.0, "duplicate": 2.5, "second": 3}, xor_mse=0.005)
        self.assertTrue(evaluate("BUG-01", spec, actual)["accepted"])
        for wrong in (-2 * x, 6 * x, 10.0, float("nan"), None):
            actual["gradients"]["signed"] = wrong
            self.assertFalse(evaluate("BUG-01", spec, actual)["accepted"])
        del spec["gradients"]["second"]
        with self.assertRaisesRegex(ValueError, "gradient categories"):
            evaluate("BUG-01", spec, actual)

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
        for case in actual["cli_cases"].values():
            case["legacy_json"] = dict(case)
        actual["cli_cases"]["ok"]["legacy_json"]["stdout"] = '{\n"complete": true\n}\n'
        self.assertTrue(evaluate("FEAT-01", spec, actual)["accepted"])
        legacy = actual["cli_cases"]["ok"]["legacy_json"]
        legacy["stdout"] = '{"complete": false}\n'
        self.assertFalse(evaluate("FEAT-01", spec, actual)["accepted"])
        legacy["stdout"] = '{"complete": true}\n'
        for bad in ('{"complete": 1}\n', '{"complete": 1e999}\n', '{"complete": true}', '{"complete": true}\n\n',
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
