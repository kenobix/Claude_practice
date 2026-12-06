"""Run selected safety regressions against intentionally broken temporary copies."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


MUTANTS = (
    ("quorum", "matched[MAJORITY - 1]", "matched[0]",
     "tests.test_audit.IndependentTests.test_fixed_event_traces", "direct commit without durable majority"),
    ("current term", "if index > state.commit and term_at(store.log, index) == store.term:",
     "if index > state.commit:",
     "tests.test_audit.IndependentTests.test_fixed_event_traces", "direct commit of previous-term entry"),
    ("vote freshness", "and log_is_current(old.log, rpc)", "and True",
     "tests.test_consensus.ConsensusTests.test_vote_compares_term_before_index_and_rejects_shorter_equal_term",
     "stale candidate gained a vote"),
)


def main():
    root = Path(__file__).resolve().parents[1]
    for label, needle, replacement, test, failure in MUTANTS:
        with TemporaryDirectory(prefix="raft-mutant-") as path:
            scratch = Path(path)
            shutil.copy(root / "raft.py", scratch)
            shutil.copytree(root / "tests", scratch / "tests", ignore=shutil.ignore_patterns("__pycache__"))
            product = scratch / "raft.py"
            source = product.read_text()
            if source.count(needle) != 1:
                raise ValueError(f"ambiguous mutation site: {needle}")
            product.write_text(source.replace(needle, replacement))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", test],
                                    cwd=scratch, capture_output=True, text=True, timeout=15)
            if result.returncode != 1 or "FAIL:" not in result.stderr or failure not in result.stderr:
                raise RuntimeError(f"{label} did not fail the expected assertion\n{result.stderr}")
            print(f"{label}: {test} rejected mutant ({failure})")
            print(result.stderr.rstrip())


if __name__ == "__main__":
    main()
