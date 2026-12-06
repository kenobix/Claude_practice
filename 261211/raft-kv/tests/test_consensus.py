import unittest
from unittest.mock import patch

from raft import Cluster, Command, Entry, Vote, log_is_current
from tests.contract import (NODES, NORMAL_KV, NORMAL_REPLIES, OLD_PREFIX_KV,
                            PARTITION_KV, PARTITION_REPLIES, SEED)
from tests.scenarios import leader, normal, of_kind, older_prefix, partitioned


class ConsensusTests(unittest.TestCase):
    def test_no_fault_replicates_put_and_delete(self):
        cluster = normal()
        leaders = of_kind(cluster, "leader")
        self.assertEqual([(e["node"], e["term"]) for e in leaders], [("A", 1)])
        self.assertEqual(tuple(e["request"] for e in of_kind(cluster, "ack")), NORMAL_REPLIES)
        for node in NODES:
            self.assertEqual(cluster.snapshot(node)["kv"], NORMAL_KV)
            self.assertEqual(cluster.snapshot(node)["applied"], 3)
        self.assertEqual(normal().trace, cluster.trace)

    def test_partition_minority_never_acknowledges_and_conflict_is_repaired(self):
        cluster = partitioned()
        self.assertEqual(tuple(e["request"] for e in of_kind(cluster, "ack")), PARTITION_REPLIES)
        self.assertEqual(len({e["term"] for e in of_kind(cluster, "leader")}), len(of_kind(cluster, "leader")))
        a_log = cluster.snapshot("A")["log"]
        self.assertEqual(tuple(e.command.request for e in a_log), PARTITION_REPLIES)
        old_tail = [e["log"][1] for e in of_kind(cluster, "save")
                    if e["node"] == "A" and len(e["log"]) == 2][0]
        self.assertEqual(old_tail.command.request, "lost")
        for node in NODES:
            self.assertEqual(cluster.snapshot(node)["log"], a_log)
            self.assertEqual(cluster.snapshot(node)["kv"], PARTITION_KV)

    def test_old_term_needs_a_current_term_entry(self):
        cluster = older_prefix()
        new = leader(cluster, ("B", "C"))
        self.assertEqual(new, "B")
        for node in ("B", "C"):
            self.assertEqual(cluster.snapshot(node)["log"][0].command.request, "hold")
            self.assertEqual(cluster.snapshot(node)["commit"], 0)
            self.assertEqual(cluster.snapshot(node)["kv"], {})
        self.assertEqual(of_kind(cluster, "ack"), [])
        cluster.submit(new, "next", "put", "next", "v2")
        cluster.run(170)
        for node in ("B", "C"):
            self.assertEqual(cluster.snapshot(node)["applied"], 2)
            self.assertEqual(cluster.snapshot(node)["kv"], OLD_PREFIX_KV)
        self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], ["next"])

    def test_vote_compares_term_before_index_and_rejects_shorter_equal_term(self):
        command = Command("vote-fixture", "put", "k", "v")
        log = (Entry(1, command), Entry(2, command))
        self.assertFalse(log_is_current(log, Vote(5, 100, 1)))
        self.assertFalse(log_is_current(log, Vote(5, 1, 2)))
        self.assertTrue(log_is_current(log, Vote(5, 1, 3)))
        self.assertTrue(log_is_current(log, Vote(5, 2, 2)))

        cluster = Cluster(SEED)
        cluster.isolate("C")
        cluster.run(35)
        cluster.submit("A", "base", "put", "base", "v1")
        cluster.run(65)
        cluster.link("C", "A", up=True)
        cluster.link("C", "B", up=True)
        cluster.run(160)
        requests = [e for e in of_kind(cluster, "receive") if e["rpc"] == "Vote" and e["node"] == "C"]
        first_term = min(e["body"][0] for e in requests)
        ids = {e["number"] for e in requests if e["body"][0] == first_term}
        replies = [e for e in of_kind(cluster, "send") if e["rpc"] == "Voted" and e["reply_to"] in ids]
        self.assertEqual({e["node"] for e in replies}, {"A", "B"})
        self.assertTrue(all(not e["body"][1] for e in replies), "stale candidate gained a vote")
        self.assertFalse(any(e["node"] == "C" for e in of_kind(cluster, "leader")))

    def test_nonleader_invalid_boundaries_and_absent_delete(self):
        cluster = Cluster(SEED)
        with self.assertRaises(ValueError):
            cluster.run(2001)
        with self.assertRaises(ValueError):
            cluster.at(-1, cluster.heal)
        with self.assertRaisesRegex(TypeError, "callable"):
            cluster.at(0, None)
        with self.assertRaises(ValueError):
            cluster.submit("A", "bad", "put", "key")
        cluster.submit("B", "too-early", "put", "x", "y")
        cluster.run(35)
        with self.assertRaises(ValueError):
            cluster.submit("A", "too-early", "delete", "x")
        cluster.submit("A", "missing", "delete", "x")
        cluster.run(60)
        self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], ["missing"])
        self.assertEqual(cluster.snapshot("C")["kv"], {})

    def test_submit_does_not_consume_request_id_when_queue_is_full(self):
        cluster = Cluster(SEED)
        with patch("raft.MAX_EVENTS", len(NODES)):
            with self.assertRaisesRegex(RuntimeError, "queue limit"):
                cluster.submit("A", "retry", "put", "x", "v")
        self.assertEqual(of_kind(cluster, "submit"), [])
        cluster.run(35)
        cluster.submit("A", "retry", "put", "x", "v")
        with self.assertRaisesRegex(ValueError, "new nonempty string"):
            cluster.submit("A", "retry", "put", "x", "v")
        cluster.run(60)
        self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], ["retry"])

    def test_request_id_depends_on_text_even_for_a_string_subclass(self):
        class RequestId(str):
            calls = 0

            def __hash__(self):
                self.calls += 1
                if self.calls == 2:
                    raise ValueError("second hash failed")
                return super().__hash__()

        cluster = Cluster(SEED)
        cluster.run(35)
        request = RequestId("once")
        cluster.submit("A", request, "put", "x", "v")
        with self.assertRaisesRegex(ValueError, "new nonempty string"):
            cluster.submit("A", "once", "put", "y", "v")
        cluster.run(60)
        self.assertEqual(request.calls, 0)
        self.assertEqual([e["request"] for e in of_kind(cluster, "ack")], ["once"])
        self.assertEqual(cluster.snapshot("C")["kv"], {"x": "v"})

    def test_scheduled_actions_cannot_reenter_run(self):
        cluster = Cluster(SEED)
        cluster.at(0, cluster.run, 5)
        with self.assertRaisesRegex(RuntimeError, "scheduled action"):
            cluster.run(1)
        self.assertEqual(cluster.now, 0)
        cluster.at(2, cluster.at, 3, cluster.heal)
        cluster.run(3)
        self.assertEqual([e["time"] for e in of_kind(cluster, "heal")], [3])
