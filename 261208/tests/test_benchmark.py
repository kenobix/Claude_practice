from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from benchmark import run_timed


class BenchmarkTimeoutTests(unittest.TestCase):
    def test_timeout_terminates_child_of_measurement_wrapper(self):
        with tempfile.TemporaryDirectory() as directory:
            ready, escaped = (Path(directory) / name for name in ("ready", "escaped"))
            child = ("from pathlib import Path; import sys,time; Path(sys.argv[1]).touch(); "
                     "time.sleep(1); Path(sys.argv[2]).touch()")
            command = ["/usr/bin/time", sys.executable, "-B", "-c", child, str(ready), str(escaped)]
            with self.assertRaises(subprocess.TimeoutExpired):
                run_timed(command, subprocess.DEVNULL, subprocess.DEVNULL, timeout=0.4)
            self.assertTrue(ready.exists(), "the measured process must have started")
            time.sleep(0.75)
            self.assertFalse(escaped.exists(), "the measured child survived the timeout")
