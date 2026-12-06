import unittest
from unittest.mock import patch

from raft import Append, Appended, Cluster
from tests.contract import NODES, SEED
from tests.scenarios import of_kind, restart_case


class RecoveryTests(unittest.TestCase):
    def test_restart_with_full_queue_keeps_node_stopped_until_retry(self):
        cluster = Cluster(SEED)
        cluster.stop("B")
        stopped = cluster.snapshot("B")
        with patch("raft.MAX_EVENTS", len(NODES)):
            with self.assertRaisesRegex(RuntimeError, "queue limit"):
                cluster.restart("B")
        self.assertEqual(cluster.snapshot("B"), stopped)
        self.assertEqual(of_kind(cluster, "restart"), [])

        cluster.restart("B")
        cluster.run(80)
        control = Cluster(SEED)
        control.stop("B")
        control.restart("B")
        control.run(80)
        self.assertEqual(cluster.trace, control.trace)

    def test_leader_crash_at_each_write_apply_and_ack_boundary(self):
        cases = (
            ("before_save", "local_append", False, False, False),
            ("after_save", "local_append", True, False, False),
            ("before_apply", "apply", True, True, False),
            ("before_ack", "ack", True, True, False),
            ("after_ack", "ack", True, True, True),
        )
        for point, action, stored, retained, replied in cases:
            with self.subTest(point=point):
                cluster, before, restarted = restart_case(point, action)
                self.assertEqual([(e["point"], e["action"]) for e in of_kind(cluster, "fault")],
                                 [(point, action)])
                self.assertIsNone(before["role"])
                self.assertEqual(restarted["role"], "follower")
                for key in ("term", "vote", "log"):
                    self.assertEqual(restarted[key], before[key])
                self.assertEqual(restarted["applied"], 0)
                self.assertEqual(restarted["kv"], {})
                self.assertEqual(len(before["log"]), 2 if stored else 1)
                expected = {"base": "v1", "next": "v3"}
                response_ids = ["base", "successor"]
                committed_ids = ["base", "successor"]
                if retained:
                    expected["inflight"] = "v2"
                    committed_ids.insert(1, "interrupted")
                if replied:
                    response_ids.insert(1, "interrupted")
                self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], response_ids)
                for node in NODES:
                    state = cluster.snapshot(node)
                    self.assertEqual(state["kv"], expected)
                    self.assertEqual([entry.command.request for entry in state["log"]], committed_ids)
                    self.assertEqual(state["applied"], len(committed_ids))

    def test_vote_and_append_replies_follow_a_successful_save(self):
        for point in ("before_save", "after_save"):
            with self.subTest(point=point, action="vote"):
                cluster = Cluster(SEED)
                cluster.crash_at("B", point, "vote")
                cluster.run(35)
                self.assertIsNone(cluster.snapshot("B")["role"])
                self.assertEqual(cluster.snapshot("B")["term"], 1)
                self.assertEqual(cluster.snapshot("B")["vote"], "A" if point == "after_save" else None)
                self.assertFalse(any(e["node"] == "B" and e["rpc"] == "Voted"
                                     for e in of_kind(cluster, "send")))
                cluster.restart("B")
                cluster.run(65)
                self.assertEqual(cluster.snapshot("B")["term"], 1)

            with self.subTest(point=point, action="append"):
                cluster = Cluster(SEED)
                cluster.run(35)
                cluster.crash_at("B", point, "append")
                cluster.submit("A", "base", "put", "base", "v1")
                cluster.run(65)
                before = cluster.snapshot("B")
                self.assertIsNone(before["role"])
                self.assertEqual(len(before["log"]), 1 if point == "after_save" else 0)
                self.assertFalse(any(e["node"] == "B" and e["rpc"] == "Appended" and e["body"][2] == 1
                                     for e in of_kind(cluster, "send")))
                cluster.restart("B")
                cluster.run(110)
                self.assertEqual(cluster.snapshot("B")["kv"], {"base": "v1"})
                self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], ["base"])

    def test_delayed_reply_and_dropped_append_converge_after_stable_delivery(self):
        cluster = Cluster(SEED)
        cluster.run(35)
        cluster.drop_next("A", "B", Append)
        cluster.set_delay("B", "A", 40)
        cluster.submit("A", "base", "put", "x", "v1")
        cluster.run(55)
        cluster.set_delay("B", "A", 1)
        cluster.submit("A", "next", "put", "x", "v2")
        cluster.run(120)
        self.assertTrue(any(e["reason"] == "injected" for e in of_kind(cluster, "drop")))
        matching = [e["body"][2] for e in of_kind(cluster, "receive")
                    if e["node"] == "B" and e["rpc"] == Appended.__name__ and e["body"][3]]
        self.assertTrue(any(a > b for a, b in zip(matching, matching[1:])))
        for node in NODES:
            self.assertEqual(cluster.snapshot(node)["kv"], {"x": "v2"})
            self.assertEqual(cluster.snapshot(node)["applied"], 2)
