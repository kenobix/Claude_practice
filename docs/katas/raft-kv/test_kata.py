import importlib
import os
import unittest


impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_vote_prefers_term_before_index_and_keeps_vote(self):
        self.assertTrue(impl.may_vote(None, "B", (2, 4), (3, 1)))
        self.assertFalse(impl.may_vote(None, "B", (2, 4), (1, 20)))
        self.assertFalse(impl.may_vote("B", "B", (2, 4), (2, 3)))
        self.assertTrue(impl.may_vote("B", "B", (2, 4), (2, 4)))
        self.assertFalse(impl.may_vote("C", "B", (2, 4), (3, 1)))

    def test_old_term_stays_uncommitted_until_current_term_reaches_quorum(self):
        self.assertEqual(impl.commit_position(3, (1, 2, 3), (3, 2, 2), 0), 0)
        self.assertEqual(impl.commit_position(3, (1, 2, 3), (3, 3, 2), 0), 3)
        self.assertEqual(impl.commit_position(3, (1, 2, 3), (3, 0, 0), 1), 1)
        self.assertEqual(impl.commit_position(1, (), (0, 0, 0), 0), 0)

    def test_anchor_and_conflicting_suffix(self):
        log = ((1, "a"), (2, "b"), (2, "c"))
        self.assertIsNone(impl.repair(log, 4, 2, ()))
        self.assertIsNone(impl.repair(log, 2, 3, ((4, "x"),)))
        self.assertEqual(impl.repair(log, 1, 1, ((3, "x"),)), ((1, "a"), (3, "x")))
        self.assertEqual(impl.repair((), 0, 0, ((1, "a"),)), ((1, "a"),))

    def test_heartbeat_and_retransmission_preserve_extra_suffix(self):
        log = ((1, "a"), (2, "b"), (2, "c"))
        self.assertEqual(impl.repair(log, 1, 1, ()), log)
        self.assertEqual(impl.repair(log, 1, 1, ((2, "b"),)), log)
