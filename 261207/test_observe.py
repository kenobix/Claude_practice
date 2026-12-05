import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluate import evaluate
from observe import collect
from worker import WorkerResult


LIMITS = {"timeout_seconds": 3, "memory_bytes": 256 * 1024 * 1024, "output_bytes": 4096}


class ObserverTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.stage = self.root / "stage"
        self.stage.mkdir(mode=0o700)
        self.evidence = self.root / "evidence"
        self.job = {"stage": str(self.stage), "entry": "entry.py", "args": ["fixture"]}

    def test_pcap_collects_both_formats_without_granting_quality_gates(self):
        plan = {"case_id": "FEAT-01", "limits": LIMITS, "cli_cases": {"empty": self.job}}
        with patch("observe.run_worker", side_effect=[
            WorkerResult(2, False, False, b"", b"E_LIMIT\n", None),
            WorkerResult(2, False, False, b"", b"E_LIMIT\n", None),
        ]) as worker:
            observed = collect(plan, self.evidence)
        self.assertEqual([call.kwargs["args"] for call in worker.call_args_list],
                         [("fixture", "--format", "jsonl"), ("fixture", "--format", "json")])
        self.assertEqual(observed["cli_cases"]["empty"]["legacy_json"]["exit"], 2)
        self.assertEqual(observed["gates"], {})
        self.assertEqual((self.evidence / "worker-001.stderr").read_bytes(), b"E_LIMIT\n")
        self.assertEqual((self.evidence / "worker-001.stderr").stat().st_mode & 0o777, 0o600)

    def test_keeps_capped_worker_evidence_without_writing_observations(self):
        plan = {"case_id": "BUG-01", "limits": LIMITS, "gradients": {"one": self.job}, "xor": self.job}
        with patch("observe.run_worker", return_value=WorkerResult(0, False, True, b"5", b"", None)):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                collect(plan, self.evidence)
        self.assertEqual((self.evidence / "worker-001.stdout").read_bytes(), b"5")
        self.assertFalse((self.evidence / "observations.json").exists())

    def test_worker_cannot_receive_private_evidence_directory(self):
        plan = {"case_id": "BUG-01", "limits": LIMITS, "gradients": {"one": self.job}, "xor": self.job}
        with patch("observe.run_worker") as worker:
            with self.assertRaisesRegex(ValueError, "overlap"):
                collect(plan, self.stage / "evidence")
        worker.assert_not_called()
        self.assertFalse((self.stage / "evidence").exists())

    def test_worker_cannot_read_private_plan_through_staging(self):
        plan = {"case_id": "BUG-01", "limits": LIMITS, "gradients": {"one": self.job}, "xor": self.job}
        with patch("observe.run_worker") as worker:
            with self.assertRaisesRegex(ValueError, "execution plan"):
                collect(plan, self.evidence, plan_path=self.stage / "plan.json")
        worker.assert_not_called()
        self.assertFalse(self.evidence.exists())

    @unittest.skipUnless(os.environ.get("B1_TEST_WORKER") == "1", "requires the WSL2 worker preflight")
    def test_real_isolated_scalars_reach_evaluator_without_expected_values(self):
        (self.stage / "entry.py").write_text("import sys\nprint(2 * float(sys.argv[1]))\n", encoding="utf-8")
        values = {"signed": ("signed_paths", -3), "edges": ("duplicate_edges", 4),
                  "again": ("repeated_backward", 2)}
        plan = {"case_id": "BUG-01", "limits": LIMITS, "gradients": {
            name: {**self.job, "args": [str(value / 2)]} for name, (_, value) in values.items()},
            "xor": {**self.job, "args": ["0.005"]}}
        observed = collect(plan, self.evidence)
        self.assertEqual(observed["gradients"], {name: value for name, (_, value) in values.items()})
        spec = {"case_id": "BUG-01", "gradients": {
            name: {"kind": kind, "analytic": value, "central": value, "abs_tol": 1e-8}
            for name, (kind, value) in values.items()}}
        result = evaluate("BUG-01", spec, observed)
        self.assertFalse(result["accepted"])
        self.assertEqual([row["status"] for row in result["checks"]],
                         ["missing"] * 5 + ["pass"] * 4)


if __name__ == "__main__":
    unittest.main()
