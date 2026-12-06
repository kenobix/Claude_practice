"""In isolated copies, verify that four wrong operators fail the intended assertion."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    ("nested-missing-match", "                    yield lhs + rhs",
     "                    yield lhs + rhs\n                    break",
     "tests.test_join.JoinSQL.test_duplicate_matches_and_nulls"),
    ("hash-drops-duplicate", "            buckets[key].append(rhs)",
     "            buckets[key] = [rhs]",
     "tests.test_join.JoinSQL.test_duplicate_matches_and_nulls"),
    ("where-accepts-unknown", "if evaluate(predicate, row) is True:",
     "if evaluate(predicate, row) is not False:",
     "tests.test_basic.BasicSQL.test_selection_three_valued_and_parentheses"),
    ("index-wrong-key", "return self.buckets.get(value, ())",
     "return self.buckets.get(2, ())",
     "tests.test_index.IndexPlanSQL.test_hash_index_preserves_duplicate_hits_and_residuals"),
]


def main():
    for name, old, new, test in MUTANTS:
        with TemporaryDirectory(prefix="sql-mutation-") as scratch:
            isolated = Path(scratch)
            for directory in ("mini_sql", "tests"):
                shutil.copytree(ROOT / directory, isolated / directory,
                                ignore=shutil.ignore_patterns("__pycache__"))
            path = isolated / "mini_sql" / "engine.py"
            source = path.read_text()
            if source.count(old) != 1:
                raise RuntimeError(f"{name}: mutation site is missing or ambiguous")
            path.write_text(source.replace(old, new))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", test],
                                    cwd=isolated, capture_output=True, text=True, timeout=15)
            if result.returncode != 1 or "FAIL: " not in result.stderr or "ERROR: " in result.stderr:
                raise RuntimeError(f"{name}: expected a result assertion failure\n{result.stderr}")
            print(f"{name}: rejected by {test}")
            print(result.stderr.rstrip())


if __name__ == "__main__":
    main()
