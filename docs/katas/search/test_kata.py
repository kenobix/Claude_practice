import importlib
import math
import os
from pathlib import Path
import sys
import unittest

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))
sys.path.append(str(Path(__file__).resolve().parents[3] / "261209"))
from reference import FullScan


class Grade(unittest.TestCase):
    def test_postings_and_tie_at_cutoff(self):
        index = impl.Index([("z", "a a"), ("a", "a a"), ("unused", "b")])
        self.assertEqual(index.postings["a"], {"a": 2, "z": 2})
        self.assertEqual([doc for doc, _ in index.search("a", 1)], ["a"])

    def test_score_and_order_from_production_independent_reference(self):
        docs = [("c", "CAT fox fox"), ("a", "fox CAT"), ("b", "cat"), ("empty", "")]
        index, ref = impl.Index(docs), FullScan(docs)
        for query in ["cat", "fox cat FOX", "", "absent", "CAT absent"]:
            for k in [0, 1, 2, 10]:
                with self.subTest(query=query, k=k):
                    actual, expected = index.search(query, k), ref.search(query, k)
                    self.assertEqual([x[0] for x in actual], [x[0] for x in expected])
                    self.assertTrue(all(math.isclose(a[1], b[1], abs_tol=1e-12)
                                        for a, b in zip(actual, expected, strict=True)))

    def test_empty_index_and_invalid_k(self):
        self.assertEqual(impl.Index([]).search("a", 2), [])
        self.assertEqual(impl.Index([("a", "")]).search("a", 2), [])
        with self.assertRaises(ValueError):
            impl.Index([("a", "a")]).search("a", -1)
