"""Check two deliberately incorrect copies without changing the product source."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


MUTATIONS = (
    ("broadcast treats repeated columns as contiguous blocks",
     "for offset, value in zip(self._offsets(shape), contributions):",
     "for offset, value in zip((i // (prod(shape) // len(result)) for i in range(prod(shape))), contributions):",
     "test_reduces_both_broadcast_axes_and_scalar"),
    ("shared edge overwrites", "accumulated[index] += contribution", "accumulated[index] = contribution",
     "test_shared_edges_replaced_on_repeat_and_unreached_retained"),
)


def main():
    root = Path(__file__).resolve().parents[1]
    for name, original, mutation, detecting_test in MUTATIONS:
        with TemporaryDirectory(prefix="tensor-mutation-") as scratch:
            copy = Path(scratch)
            for directory in ["autodiff_lab", "tensor_tests"]:
                shutil.copytree(root / directory, copy / directory,
                                ignore=shutil.ignore_patterns("__pycache__"))
            target = copy / "autodiff_lab" / "tensor.py"
            code = target.read_text()
            if code.count(original) != 1:
                raise RuntimeError(f"mutation target no longer unique: {name}")
            target.write_text(code.replace(original, mutation))
            command = [sys.executable, "-B", "-m", "unittest", "discover",
                       "-s", "tensor_tests", "-p", "test_backward.py", "-v"]
            result = subprocess.run(command, cwd=copy, capture_output=True, text=True, timeout=30)
            if result.returncode != 1 or f"FAIL: {detecting_test} " not in result.stderr:
                raise RuntimeError(f"mutation was not detected by {detecting_test}: {result.stderr}")
            print(f"detected {name}: {detecting_test}")


if __name__ == "__main__":
    main()
