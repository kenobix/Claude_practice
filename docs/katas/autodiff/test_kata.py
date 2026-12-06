import importlib
import os
from pathlib import Path
import sys
import unittest

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))
sys.path.append(str(Path(__file__).resolve().parents[3] / "261206"))
from autodiff_lab import Value


class Grade(unittest.TestCase):
    def test_shared_edges(self):
        node = impl.Node
        x = node(2)
        u = x * x
        y = node(3) * u + u * u
        self.assertEqual(y.value, 28)
        gradients = impl.backward(y)
        self.assertEqual((gradients[y], gradients[u], gradients[x]), (1, 11, 44))

    def test_product_agrees_with_existing_scalar_lab(self):
        for a in [-2, 0, 1.5]:
            x, y = impl.Node(a), impl.Node(3)
            u, v = Value(a), Value(3)
            out = (x * y + x) * (x + y)
            ref = (u * v + u) * (u + v)
            ref.backward()
            self.assertEqual((impl.backward(out)[x], impl.backward(out)[y]), (u.grad, v.grad))
            self.assertNotIn(impl.Node(a), impl.backward(out))

    def test_deep_chain_and_fresh_gradients(self):
        base = impl.Node(1)
        out = base
        for _ in range(1_100):
            out = out + impl.Node(1)
        self.assertEqual(impl.backward(out)[base], 1)
        self.assertEqual(impl.backward(out)[base], 1)
        self.assertEqual(impl.backward(base), {base: 1})
