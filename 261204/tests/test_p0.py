"""CPU-only controls for the fixed P0 launcher, limits, and profiler output."""

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import torch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import p0_profile
import p0_run
from minilm.model import DecoderLM, ModelConfig
from minilm.train import FORMAT

UUID = "GPU-01234567-89ab-cdef-0123-456789abcdef"
XML = f"""<nvidia_smi_log><driver_version>617.42</driver_version><gpu>
<product_name>NVIDIA GeForce RTX 5070 Ti</product_name><uuid>{UUID}</uuid>
<fb_memory_usage><total>16303 MiB</total><used>2012 MiB</used></fb_memory_usage>
<temperature><gpu_temp>42 C</gpu_temp></temperature>
<gpu_power_readings><instant_power_draw>65.57 W</instant_power_draw>
<current_power_limit>300.00 W</current_power_limit></gpu_power_readings>
<processes>{{rows}}</processes></gpu></nvidia_smi_log>"""


def row(pid, kind):
    return f"<process_info><pid>{pid}</pid><type>{kind}</type></process_info>"


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "run"
        p0_run.create_output(self.output)
        self.memory = {"MemAvailable": 3 * p0_run.GIB_KIB, "SwapTotal": 1024, "SwapFree": 1000}

    def test_approved_limits_and_positive_worker_visibility(self):
        gpu = p0_run.parse_gpu(XML.format(rows=row(55, "C") + row(33, "G")))
        self.assertEqual(gpu.compute_pids, {55})
        self.assertAlmostEqual(gpu.power_w, 65.57)
        with (patch.object(p0_run, "read_gpu", return_value=gpu),
              patch.object(p0_run, "proc_values",
                           side_effect=[self.memory, {"VmHWM": 3 * p0_run.GIB_KIB - 1}])):
            child = Mock(pid=55, **{"poll.return_value": None})
            self.assertEqual(p0_run.sample(self.output, child=child, require_worker=True), (UUID, "617.42", 24))

    def test_unknown_inventory_and_unknown_process_type(self):
        report = XML.format(rows="None")
        self.assertEqual(p0_run.parse_gpu(report).compute_pids, set())
        for invalid in (report.replace("<processes>None</processes>", ""),
                        XML.format(rows=""), XML.format(rows="N/A"), XML.format(rows=row(3, "unknown"))):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(p0_run.Stop, "process inventory"):
                p0_run.parse_gpu(invalid)

    def test_missing_worker_and_foreign_compute_are_refused(self):
        child = Mock(pid=55, **{"poll.return_value": None})
        for entries, error in (("None", "positively identify"), (row(21, "C+G"), "another GPU")):
            with (patch.object(p0_run, "read_gpu", return_value=p0_run.parse_gpu(XML.format(rows=entries))),
                  patch.object(p0_run, "proc_values", side_effect=[self.memory, {"VmHWM": 100}]),
                  self.assertRaisesRegex(p0_run.Stop, error)):
                p0_run.sample(self.output, child=child, require_worker=True)
        self.assertFalse((self.output / "start-forward").exists())

    def test_worker_exit_during_sample_is_not_a_missing_live_pid(self):
        gpu = p0_run.parse_gpu(XML.format(rows="None"))
        child = Mock(pid=55, **{"poll.return_value": 0})
        with (patch.object(p0_run, "read_gpu", return_value=gpu),
              patch.object(p0_run, "proc_values", side_effect=[self.memory, p0_run.Stop("PID exited")])):
            self.assertEqual(p0_run.sample(self.output, child=child, require_worker=True), (UUID, "617.42", 24))

    def test_resource_boundaries(self):
        nominal = XML.format(rows="None")
        for report, memory, expected, problem in [
            (nominal.replace("42 C", "80 C"), self.memory, None, "limit reached"),
            (nominal.replace("2012 MiB", "8635 MiB").replace("16303 MiB", "10000 MiB"),
             self.memory, None, "limit reached"),
            (nominal, dict(self.memory, MemAvailable=self.memory["MemAvailable"] - 1), None, "limit reached"),
            (nominal, self.memory, (UUID, "617.42", 23), "swap usage changed"),
            (nominal.replace("65.57 W", "300.01 W"), self.memory, None, "power limit"),
            (nominal.replace("42 C", "N/A"), self.memory, None, "measurement unavailable"),
        ]:
            with self.subTest(problem=problem), self.assertRaisesRegex(p0_run.Stop, problem):
                gpu = p0_run.parse_gpu(report)
                with (patch.object(p0_run, "read_gpu", return_value=gpu),
                      patch.object(p0_run, "proc_values", return_value=memory)):
                    p0_run.sample(self.output, expected)
        with (patch.object(p0_run, "read_gpu", return_value=p0_run.parse_gpu(nominal)),
              patch.object(p0_run, "proc_values", side_effect=[self.memory, {"VmHWM": 3 * p0_run.GIB_KIB}]),
              self.assertRaisesRegex(p0_run.Stop, "limit reached")):
            p0_run.sample(self.output, child=type("Worker", (), {"pid": 55})())

    def test_exclusive_output_and_internal_paths(self):
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        for name in ("home", "cache", "tmp"):
            self.assertEqual((self.output / name).stat().st_mode & 0o777, 0o500)
        untouched = self.output / "prior.txt"
        untouched.write_text("preserve")
        with self.assertRaises(FileExistsError):
            p0_run.create_output(self.output)
        self.assertEqual(untouched.read_text(), "preserve")
        (self.output / "escape").symlink_to(untouched)
        with self.assertRaisesRegex(p0_run.Stop, "file type"):
            p0_run.output_size(self.output)

    def test_monitor_failure_never_starts_worker(self):
        with (patch.object(p0_run, "sample", side_effect=p0_run.Stop("missing telemetry")),
              patch.object(p0_run.subprocess, "Popen") as spawn,
              self.assertRaisesRegex(p0_run.Stop, "missing telemetry")):
            p0_run.supervise(self.output, ["ignored"], Path("unused"), "fixed-sha")
        spawn.assert_not_called()

    def test_postflight_failure_prevents_completed_status(self):
        script = """import pathlib, sys, time
root = pathlib.Path(sys.argv[2])
(root / 'cuda-ready').touch()
while not (root / 'start-forward').exists():
    time.sleep(0.01)
(root / 'summary.json').write_text('{}')
"""
        reads = []

        def fake_sample(_out, _expected=None, child=None, require_worker=False):
            if child is None and reads:
                raise p0_run.Stop("postflight unavailable")
            reads.append(require_worker)
            return (UUID, "617.42", 24)

        with (patch.object(p0_run, "sample", side_effect=fake_sample),
              patch.object(p0_run, "INTERVAL", 0.05),
              self.assertRaisesRegex(p0_run.Stop, "postflight unavailable")):
            p0_run.supervise(self.output, [sys.executable, "-B", "-c", script], Path("archive"), "fixed-sha")
        self.assertIn(True, reads)
        self.assertNotIn('"event": "complete"', (self.output / "run.jsonl").read_text())

    def test_reaped_worker_rss_stops_an_otherwise_complete_run(self):
        script = """import pathlib, sys, time
root = pathlib.Path(sys.argv[2])
(root / 'cuda-ready').touch()
while not (root / 'start-forward').exists():
    time.sleep(0.01)
(root / 'summary.json').write_text('{}')
"""
        with (patch.object(p0_run, "sample", return_value=(UUID, "617.42", 24)),
              patch.object(p0_run, "INTERVAL", 0.05),
              patch.object(p0_run.resource, "getrusage", return_value=Mock(ru_maxrss=3 * p0_run.GIB_KIB)),
              self.assertRaisesRegex(p0_run.Stop, "peak RSS of a reaped child")):
            p0_run.supervise(self.output, [sys.executable, "-B", "-c", script], Path("archive"), "fixed-sha")
        self.assertNotIn('"event": "complete"', (self.output / "run.jsonl").read_text())

    def test_monitor_stop_reaps_term_ignoring_worker(self):
        script = """import pathlib, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
out = pathlib.Path(sys.argv[2])
(out / 'cuda-ready').touch()
time.sleep(30)
"""
        worker = []

        def fake_sample(_out, _expected=None, child=None, require_worker=False):
            if require_worker:
                worker.append(child)
                raise p0_run.Stop("competing context")
            return (UUID, "617.42", 24)

        with (patch.object(p0_run, "sample", side_effect=fake_sample),
              patch.object(p0_run, "INTERVAL", 0.05),
              self.assertRaisesRegex(p0_run.Stop, "competing context")):
            p0_run.supervise(self.output, [sys.executable, "-B", "-c", script], Path("archive"), "fixed-sha")
        self.assertEqual(len(worker), 1)
        self.assertEqual(worker[0].returncode, -signal.SIGKILL)
        self.assertFalse((self.output / "start-forward").exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(worker[0].pid, 0)

    def test_external_deadline_uses_term_and_kill(self):
        started = time.monotonic()
        for code, expected in [("import time; time.sleep(30)", 124),
                               ("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)", 137)]:
            result = subprocess.run(
                ["/usr/bin/timeout", "--kill-after=0.25s", "0.3s", sys.executable, "-B", "-c", code],
                capture_output=True, timeout=3,
            )
            status = result.returncode if result.returncode >= 0 else 128 - result.returncode
            self.assertEqual(status, expected)
        self.assertLess(time.monotonic() - started, 3)


class CpuProfileTests(unittest.TestCase):
    def test_forward_and_cpu_trace_with_fixed_synthetic_fixture(self):
        model = DecoderLM(ModelConfig(24, 256, 8, 2, 1, 16))
        torch.set_num_threads(1)
        before = {name: value.detach().clone() for name, value in model.state_dict().items()}
        with tempfile.TemporaryDirectory() as tmp:
            report = p0_profile.profile_model(model, Path(tmp), "cpu", {"fixture": "synthetic"})
            self.assertEqual(report, json.loads((Path(tmp) / "summary.json").read_bytes()))
            self.assertEqual(report["trace_status"], "gpu_events_unavailable")
            self.assertEqual(len(report["trace_samples"]), 6)
            self.assertTrue(all(row["forward_ranges"] == 5 for row in report["trace_samples"]))
            self.assertEqual(set(report["baseline"]), {"32x1", "128x4"})
            self.assertTrue(all(len(case["trials"]) == 10 for case in report["baseline"].values()))
            self.assertTrue(all(case["cuda_median_ms"] is None for case in report["baseline"].values()))
            self.assertEqual(len(list(Path(tmp).glob("trace-*.json"))), 6)
        for name, tensor in model.state_dict().items():
            self.assertTrue(torch.equal(tensor, before[name]))

    def test_frozen_checkpoint_round_trip_and_tamper_with_synthetic_artifacts(self):
        model = DecoderLM(ModelConfig(24, 256, 8, 2, 1, 16))
        model_args = asdict(model.config)
        pilot_config = {"fixture": "synthetic"}

        def persist_json(path, value):
            raw = json.dumps(value).encode()
            path.write_bytes(raw)
            return hashlib.sha256(raw).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            configs = root / "configs"
            configs.mkdir()
            (root / "l3/l3").mkdir(parents=True)
            (root / "l3/checkpoints").mkdir()
            settings = persist_json(configs / "l1.json", {"model": model_args})
            pilot = persist_json(configs / "pilot.json", pilot_config)
            inputs = {"model_config": settings, "pilot_config": pilot, "tokenizer": "unused"}
            checkpoint = root / "l3/checkpoints/last.pt"
            torch.save({
                "format": FORMAT, "step": 1345, "tokens": 1000000, "epoch": 0, "offset": 0,
                "model": model.state_dict(), "optimizer": {}, "scheduler": {},
                "cpu_rng": None, "cuda_rng": None, "deadline": None,
                "signature": {"config": pilot_config, "model": model_args, "data": inputs,
                              "device": "cuda", "torch": str(torch.__version__)},
            }, checkpoint)
            entry = {"generation": "last", "step": 1345, "tokens": 1000000,
                     "sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest()}
            selected = p0_profile.SELECTED
            fingerprint = p0_profile.tensor_fingerprint(model.state_dict())
            policy = persist_json(configs / "l3.json", {"initial_seed": 17, "checkpoints": {selected: entry}})
            frozen = persist_json(root / "l3/l3/frozen-test.json", {
                "selected": selected, "selected_checkpoint": entry, "fingerprints": {selected: fingerprint},
                "identity": {"python": sys.version.split()[0], "torch": str(torch.__version__), "inputs": inputs},
            })
            with (patch.object(p0_profile, "MINILM", root), patch.object(p0_profile, "POLICY_SHA256", policy),
                  patch.object(p0_profile, "L3_FROZEN_SHA256", frozen)):
                restored, metadata = p0_profile.frozen_model(root)
                self.assertEqual(metadata["model_sha256"], fingerprint)
                self.assertEqual(p0_profile.tensor_fingerprint(restored.state_dict()), fingerprint)
                with checkpoint.open("ab") as file:
                    file.write(b"tamper")
                with self.assertRaisesRegex(ValueError, "checkpoint SHA-256 differs"):
                    p0_profile.frozen_model(root)

    def test_each_output_type_fits_the_aggregate_budget(self):
        self.assertLessEqual(6 * p0_run.TRACE_LIMIT + 2 * p0_run.FILE_LIMIT + 3 * p0_run.SUMMARY_LIMIT,
                             p0_run.OUTPUT_LIMIT)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "oversized.json"
            with self.assertRaisesRegex(p0_run.Stop, "summary exceeds"):
                p0_profile.write_json(file, {"payload": "x" * p0_run.SUMMARY_LIMIT})
            self.assertFalse(file.exists())

    def test_nonfinite_forward_is_refused(self):
        with self.assertRaisesRegex(p0_run.Stop, "non-finite"):
            p0_profile.assert_finite(torch.tensor([float("nan")]))

    def test_cuda_trace_requires_real_kernel_activity(self):
        base_events = [{"cat": "user_annotation", "name": p0_profile.RANGE, "ph": "X"} for _ in range(5)]
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.json"
            p0_profile.write_json(trace, {"traceEvents": base_events + [
                {"cat": "cuda_runtime", "name": "cudaLaunchKernel", "ph": "X"},
            ]})
            self.assertEqual(p0_profile.summarize_trace(trace)["gpu_kernel_events"], 0)
            p0_profile.write_json(trace, {"traceEvents": base_events + [
                {"cat": "kernel", "name": "kernel", "ph": "X"},
            ]})
            self.assertEqual(p0_profile.summarize_trace(trace)["gpu_kernel_events"], 1)

    def test_forward_range_count_excludes_gpu_annotations(self):
        cpu = {"cat": "user_annotation", "name": p0_profile.RANGE, "ph": "X"}
        gpu = {**cpu, "cat": "gpu_user_annotation"}
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.json"
            p0_profile.write_json(trace, {"traceEvents": [cpu, gpu] * 5})
            self.assertEqual(p0_profile.summarize_trace(trace)["forward_ranges"], 5)

            for count in (0, 4, 6):
                with self.subTest(cpu_ranges=count):
                    p0_profile.write_json(trace, {"traceEvents": [cpu] * count + [gpu] * 5})
                    with self.assertRaisesRegex(p0_run.Stop, f"found {count}$"):
                        p0_profile.summarize_trace(trace)


if __name__ == "__main__":
    unittest.main()
