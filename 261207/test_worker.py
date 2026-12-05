import json
from importlib.metadata import distributions
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, call, patch

from worker import WorkerCleanupError, run_worker


BASE = "0d53354aa484e8a5f9cc17278a1829e0c3df985c"
REPO = Path(__file__).resolve().parent.parent
LIMITS = {"timeout_seconds": 3, "memory_bytes": 256 * 1024 * 1024, "output_bytes": 4096}
SCAPY_SITE = os.environ.get("B1_SCAPY_SITE")


@unittest.skipUnless(os.environ.get("B1_TEST_WORKER") == "1", "requires the WSL2 worker preflight")
class WorkerTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.stage = self.root / "stage"
        self.stage.mkdir(mode=0o700)

    def entry(self, source):
        (self.stage / "entry.py").write_text(source, encoding="utf-8")

    def test_accepted_cpu_source_runs_with_restricted_file_and_process_access(self):
        library = self.stage / "autodiff_lab"
        library.mkdir()
        for name in ("__init__.py", "value.py"):
            (library / name).write_bytes(subprocess.check_output(
                ["git", "show", f"{BASE}:261206/autodiff_lab/{name}"], cwd=REPO, timeout=3
            ))
        hidden = self.root / "outside"
        hidden.write_text("synthetic private fixture", encoding="utf-8")
        (self.stage / "alias").symlink_to(hidden)
        self.entry(
            "import json, os, resource, socket, sys\n"
            "from autodiff_lab import Value\n"
            "def denied(call):\n"
            "    try:\n"
            "        call()\n"
            "    except PermissionError:\n"
            "        return True\n"
            "    return False\n"
            "x = Value(1.25)\n"
            "(3 * (x * x) - (x * x)).backward()\n"
            "print(json.dumps({'gradient': x.grad, 'alias_denied': denied(lambda: open('alias')),\n"
            "  'write_denied': denied(lambda: open('new-file', 'w')),\n"
            "  'socket_denied': denied(lambda: socket.socket(socket.AF_UNIX)),\n"
            "  'other_pid_denied': denied(lambda: resource.prlimit(int(sys.argv[1]), resource.RLIMIT_NOFILE))}))\n"
        )
        result = run_worker(self.stage, "entry.py", args=(str(os.getpid()),), **LIMITS)
        self.assertEqual(result.exit_code, 0, result.stderr)
        self.assertFalse(result.output_at_limit)
        self.assertEqual(json.loads(result.stdout), {
            "gradient": 5.0, "alias_denied": True, "write_denied": True,
            "socket_denied": True, "other_pid_denied": True,
        })

    def test_worker_timeout_and_output_limit(self):
        self.entry("while True:\n    pass\n")
        timed = run_worker(self.stage, "entry.py", **{**LIMITS, "timeout_seconds": 0.25})
        self.assertTrue(timed.timed_out)
        self.assertLess(timed.exit_code, 0)
        self.assertIsNone(timed.unreaped_pid)

        self.entry("import os\nos.write(1, b'x' * 16384)\n")
        bounded = run_worker(self.stage, "entry.py", **LIMITS)
        self.assertFalse(bounded.timed_out)
        self.assertTrue(bounded.output_at_limit)
        self.assertEqual(len(bounded.stdout), LIMITS["output_bytes"])

    def test_cleanup_timeout_returns_unreaped_worker(self):
        self.entry("pass\n")
        worker = Mock(pid=12345)
        worker.wait.side_effect = [
            subprocess.TimeoutExpired("synthetic", LIMITS["timeout_seconds"]),
            subprocess.TimeoutExpired("synthetic", 1),
        ]
        with patch("worker.subprocess.Popen", return_value=worker), patch("worker.os.killpg") as kill:
            result = run_worker(self.stage, "entry.py", **LIMITS)
        self.assertEqual(worker.wait.call_args_list, [call(timeout=3), call(timeout=1)])
        kill.assert_called_once()
        self.assertIsNone(result.exit_code)
        self.assertTrue(result.timed_out)
        self.assertEqual(result.unreaped_pid, 12345)

    def test_interrupted_worker_retains_pid_if_cleanup_cannot_finish(self):
        self.entry("pass\n")
        worker = Mock(pid=12345)
        worker.wait.side_effect = [KeyboardInterrupt(), subprocess.TimeoutExpired("synthetic", 1)]
        with patch("worker.subprocess.Popen", return_value=worker), patch("worker.os.killpg"):
            with self.assertRaises(WorkerCleanupError) as caught:
                run_worker(self.stage, "entry.py", **LIMITS)
        self.assertEqual(caught.exception.unreaped_pid, 12345)
        self.assertIsInstance(caught.exception.__cause__, KeyboardInterrupt)

    @unittest.skipUnless(SCAPY_SITE, "requires the existing pinned PCAP 2.6.1 Scapy runtime")
    def test_offline_pcap_cli_can_read_only_staged_input(self):
        site = Path(SCAPY_SITE).resolve(strict=True)
        versions = {dist.version for dist in distributions(path=[str(site)])
                    if dist.metadata["Name"].lower() == "scapy"}
        self.assertEqual(versions, {"2.6.1"})
        shutil.copytree(site / "scapy", self.stage / "scapy", symlinks=True)
        product = "261119/pcap_analyzer"
        src = f"{product}/src/"
        filenames = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", BASE, src], cwd=REPO, text=True, timeout=3
        ).splitlines()
        self.assertTrue(filenames)
        for name in filenames:
            output = self.stage / name.removeprefix(src)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(subprocess.check_output(
                ["git", "show", f"{BASE}:{name}"], cwd=REPO, timeout=3
            ))
        (self.stage / "input.pcap").write_bytes(subprocess.check_output(
            ["git", "show", f"{BASE}:{product}/fixtures/header_only.pcap"], cwd=REPO, timeout=3
        ))
        self.entry("from pcap_analyzer.cli import main\nraise SystemExit(main())\n")
        result = run_worker(self.stage, "entry.py", args=("input.pcap", "--format", "json"), **LIMITS)
        self.assertEqual(result.exit_code, 0, result.stderr)
        self.assertFalse(result.output_at_limit)
        self.assertTrue(json.loads(result.stdout)["complete"])
        self.assertEqual(result.stderr, b"")

    def test_rejects_link_to_script_outside_staging_directory(self):
        script = self.root / "outside.py"
        script.write_text("raise AssertionError('outside entry')\n", encoding="utf-8")
        (self.stage / "entry.py").symlink_to(script)
        with self.assertRaisesRegex(ValueError, "entry must be inside"):
            run_worker(self.stage, "entry.py", **LIMITS)


if __name__ == "__main__":
    unittest.main()
