from collections import Counter
import importlib
import os
import unittest


impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_bucket_retains_duplicate_rows(self):
        rows = [(1, "x"), (None, "null"), (1, "x"), (2, "y")]
        index = impl.make_index(rows, 0)
        self.assertEqual(index, {1: [(1, "x"), (1, "x")], 2: [(2, "y")]})
        self.assertEqual(impl.index_lookup(index, 1), [(1, "x"), (1, "x")])
        self.assertEqual(impl.index_lookup(index, None), [])
        self.assertEqual(impl.index_lookup(index, 3), [])
        self.assertEqual(impl.make_index([], 0), {})

    def test_join_multiplies_multiplicity_and_has_no_null_match(self):
        left = [("a", 1), ("a", 1), ("miss", 2), ("null", None)]
        right = [(1, "x"), (1, "y"), (None, "null")]
        self.assertEqual(Counter(impl.hash_join(left, right, 1, 0)),
                         Counter({("a", 1, 1, "x"): 2, ("a", 1, 1, "y"): 2}))
        self.assertEqual(impl.hash_join(left, [], 1, 0), [])
        self.assertEqual(impl.hash_join([], right, 1, 0), [])

    def test_planner_skips_or_and_other_ineligible_predicates(self):
        OR = ("OR", ("=", "a", 1), ("=", "a", 2))
        for node in (OR, ("=", "a", None), (">", "a", 0), ("=", "b", 0), None):
            with self.subTest(node=node):
                self.assertEqual(impl.choose_access(node, {"a"}), ("TableScan",))
        node = ("AND", OR, ("AND", ("=", "a", None), ("=", "a", 0)))
        self.assertEqual(impl.choose_access(node, {"a"}), ("IndexLookup", "a", 0))

    def test_planner_uses_first_eligible_index(self):
        node = ("AND", ("=", "b", "text"), ("=", "a", 0))
        self.assertEqual(impl.choose_access(node, {"a", "b"}), ("IndexLookup", "b", "text"))
        self.assertEqual(impl.choose_access(node, {"a"}), ("IndexLookup", "a", 0))
