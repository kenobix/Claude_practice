"""Verify that targeted mutants fail their expected numeric assertions."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


MUTATIONS = [
    ("runtime.py", "round(value / scale)", "int(value / scale)",
     "tests.test_quantization.QuantizationTests.test_ties_endpoints_and_zero_scale"),
    ("runtime.py", "last_use[node.source] = index", "last_use.setdefault(node.source, index)",
     "tests.test_buffers.BufferTests.test_fanout_preserves_late_reader"),
]


def main():
    root = Path(__file__).resolve().parents[1]
    for filename, needle, replacement, test in MUTATIONS:
        with TemporaryDirectory(prefix="cpu-inference-mutant-") as scratch:
            copy = Path(scratch)
            shutil.copytree(root, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
            path = copy / filename
            original = path.read_text()
            if original.count(needle) != 1:
                raise ValueError(f"mutation site must be unique: {needle}")
            path.write_text(original.replace(needle, replacement))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", test],
                                    cwd=copy, capture_output=True, text=True, timeout=15)
            if result.returncode != 1 or "FAIL:" not in result.stderr or "AssertionError" not in result.stderr:
                raise RuntimeError(f"mutant did not trigger the expected assertion\n{result.stderr}")
            print(f"{test}: rejected mutant")
            print(result.stderr.rstrip())


if __name__ == "__main__":
    main()
