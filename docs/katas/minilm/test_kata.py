from math import e, sqrt
import importlib
import os
import unittest

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_causal_prefixes(self):
        queries = [(0, 0)] * 3
        keys = [(1, 0), (0, 1), (4, 3)]
        values = [(1, 6), (3, 4), (8, 2)]
        expected = [(1, 6), (2, 5), (4, 4)]
        self.assertEqual(impl.forward(queries, keys, values), expected)
        self.assertEqual(impl.forward([], [], []), [])
        cache = impl.Cache()
        self.assertEqual([cache.step(*entry) for entry in zip(queries, keys, values)], expected)
        self.assertEqual(len(cache.keys), 3)
        self.assertEqual(len(cache.values), 3)

    def test_scaled_attention_and_cache_against_full_forward(self):
        q = [(1, 1), (sqrt(2), 0)]
        k = [(1, 0), (0, 0)]
        v = [(2, 7), (0, 3)]
        expected = (2 * e / (e + 1), (7 * e + 3) / (e + 1))
        cache = impl.Cache()
        cache.step(q[0], k[0], v[0])
        for actual in (impl.forward(q, k, v)[1], cache.step(q[1], k[1], v[1])):
            for a, b in zip(actual, expected, strict=True):
                self.assertAlmostEqual(a, b, places=12)

    def test_stable_softmax_and_independent_instances(self):
        actual = impl.attention((2000,), [(1,), (1,)], [(2,), (6,)])
        self.assertEqual(actual, (4,))
        first, second = impl.Cache(), impl.Cache()
        key, value = [1], [8]
        first.step([0], key, value)
        key[0] = value[0] = 9
        self.assertEqual(first.step([0], [1], [2]), (5,))
        self.assertEqual(second.step([0], [1], [2]), (2,))
