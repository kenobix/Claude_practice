"""Run every lesson's answer and check that the grader detects a targeted mutation."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
MUTATIONS = {
    "autodiff": ("gradients.get(operand, 0) + gradients[node] * local",
                 "gradients[node] * local", "test_shared_edges"),
    "search": ("key=lambda item: (-item[1], item[0]))",
               "key=lambda item: -item[1])", "test_postings_and_tie_at_cutoff"),
    "stream": ("end + lateness <= current", "end + lateness < current", "test_window_boundary"),
    "kv-log": ("if checksum != crc32(log[offset:body_end]):",
               "if False:", "test_complete_crc_failure_is_not_an_incomplete_tail"),
    "verification": ("if state.durable and not state.acknowledged:",
                     "if state.written and not state.acknowledged:", "test_normal_model_and_early_ack_counterexample"),
    "minilm": ("keys[:i + 1], values[:i + 1]", "keys, values", "test_causal_prefixes"),
    "raft-kv": ("terms[index - 1] == term and sum", "sum",
                "test_old_term_stays_uncommitted_until_current_term_reaches_quorum"),
    "sql-executor": ("            buckets[key].append(row)", "            buckets[key] = [row]",
                     "test_bucket_retains_duplicate_rows"),
    "cpu-inference": ("last_use[source] = index", "last_use.setdefault(source, index)",
                      "test_fanout_late_reader"),
}


def grade(lesson, implementation, extra_path=""):
    env = dict(os.environ, KATA_IMPL=implementation, PYTHONPATH=extra_path)
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-v"]
    return subprocess.run(command, cwd=ROOT / lesson, env=env,
                          timeout=10, capture_output=True, text=True)


def main():
    for lesson, (needle, replacement, detecting_test) in MUTATIONS.items():
        reference = grade(lesson, "solution")
        if reference.returncode:
            raise RuntimeError(f"{lesson}: answer did not pass\n{reference.stderr}")
        starter = grade(lesson, "kata")
        if starter.returncode != 1 or "NotImplementedError: TODO:" not in starter.stderr:
            raise RuntimeError(f"{lesson}: expected the starter to require work\n{starter.stderr}")
        source = (ROOT / lesson / "solution.py").read_text()
        if source.count(needle) != 1:
            raise RuntimeError(f"{lesson}: mutation site no longer unique")
        with TemporaryDirectory(prefix="kata-") as scratch:
            (Path(scratch) / "mutant.py").write_text(source.replace(needle, replacement))
            wrong = grade(lesson, "mutant", scratch)
        if wrong.returncode != 1 or f"FAIL: {detecting_test} " not in wrong.stderr:
            raise RuntimeError(f"{lesson}: grader did not reject mutant as expected\n{wrong.stderr}")
        count = sum(line.endswith(" ... ok") for line in reference.stderr.splitlines())
        print(f"{lesson}: {count} answer tests passed; starter incomplete; mutant rejected by {detecting_test}")


if __name__ == "__main__":
    main()
