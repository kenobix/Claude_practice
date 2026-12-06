from copy import deepcopy
import unittest

from tests.audit import Audit, TraceViolation, dictionary
from tests.contract import GENERATED_SEEDS, NODES
from tests.scenarios import generated, leader, normal, older_prefix, partitioned, restart_case


def checked(cluster):
    return Audit().check(cluster.trace, {node: cluster.snapshot(node) for node in NODES})


class IndependentTests(unittest.TestCase):
    def test_fixed_event_traces(self):
        previous = older_prefix()
        previous.submit(leader(previous, ("B", "C")), "next", "put", "next", "v2")
        previous.run(180)
        self.assertEqual(len(checked(previous)), 2)
        self.assertEqual(len(checked(normal())), 3)
        self.assertEqual(len(checked(partitioned())), 3)
        for point, action in (("before_save", "local_append"), ("after_save", "local_append"),
                              ("before_apply", "apply"), ("before_ack", "ack"), ("after_ack", "ack")):
            with self.subTest(point=point):
                self.assertGreaterEqual(len(checked(restart_case(point, action)[0])), 2)

    def test_generated_finite_schedules(self):
        for seed in GENERATED_SEEDS:
            with self.subTest(seed=seed):
                cluster = generated(seed)
                try:
                    certified = checked(cluster)
                except TraceViolation as exc:
                    raise AssertionError(f"seed {seed}: {exc}") from exc
                self.assertEqual(certified[-1][1][0], "settled")
                expected = dictionary(entry[1] for entry in certified)
                for node in NODES:
                    self.assertEqual(cluster.snapshot(node)["kv"], expected)
                    self.assertEqual(cluster.snapshot(node)["log"], certified)

    def test_checker_distinguishes_missing_quorum_wrong_term_and_early_success(self):
        source = normal().trace
        commit = next(i for i, e in enumerate(source) if e["kind"] == "commit")
        apply = next(i for i, e in enumerate(source) if e["kind"] == "apply")
        ack = next(i for i, e in enumerate(source) if e["kind"] == "ack")
        # The first client commit is triggered by the first received nonempty successful append.
        match = max(i for i, e in enumerate(source[:commit]) if e["kind"] == "receive"
                    and e["rpc"] == "Appended" and e["body"][2] == 1)
        without_reply = source[:match] + source[match + 1:commit + 1]
        with self.assertRaisesRegex(TraceViolation, "durable majority"):
            Audit().check(without_reply)
        early = source[:apply] + [source[ack]]
        with self.assertRaisesRegex(TraceViolation, "prior commitment and application"):
            Audit().check(early)
        old = older_prefix()
        direct = deepcopy(old.trace)
        node = leader(old, ("B", "C"))
        direct.append({"time": old.now, "kind": "commit", "node": node, "index": 1,
                       "term": old.snapshot(node)["term"], "via": None})
        with self.assertRaisesRegex(TraceViolation, "previous-term"):
            Audit().check(direct)
