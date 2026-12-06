"""Verify that ranking tests detect two specific regressions."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
MUTATIONS = [
    ("postings[term][document_id] = frequency", "postings[term] = {document_id: frequency}",
     "test_document_membership_keeps_all_matching_postings"),
    ("(-match[1], match[0])", "-match[1]", "test_tied_cutoff_uses_document_id_not_insertion_order"),
]


def main():
    source = (ROOT / "search_engine" / "index.py").read_text(encoding="utf-8")
    for original, replacement, test in MUTATIONS:
        if source.count(original) != 1:
            raise RuntimeError(f"could not locate a unique mutation target for {test}")
        with TemporaryDirectory(prefix="search-mutation-") as directory:
            package = Path(directory) / "search_engine"
            shutil.copytree(ROOT / "search_engine", package, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copyfile(ROOT / "reference.py", Path(directory) / "reference.py")
            (package / "index.py").write_text(source.replace(original, replacement, 1), encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
                                     "-k", test], cwd=directory, capture_output=True, text=True, timeout=10)
        if (result.returncode != 1 or f"FAIL: {test} " not in result.stderr
                or "Ran 1 test" not in result.stderr or "FAILED (failures=1)" not in result.stderr):
            raise RuntimeError(f"invalid mutation result for {test}\n{result.stdout}{result.stderr}")
        print(result.stderr, file=sys.stderr, end="")
        print(f"detected: {test}")


if __name__ == "__main__":
    main()
