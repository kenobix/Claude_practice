import math
import unittest

from autodiff_lab import Value
from autodiff_lab.tensor import Tensor
from reference import affine, fixture, squared_loss
from test_forward import flat


class BackwardTests(unittest.TestCase):
    def assert_near(self, actual, expected):
        for index, (a, b) in enumerate(zip(actual, expected, strict=True)):
            self.assertTrue(math.isclose(a, b, abs_tol=1e-6, rel_tol=1e-5),
                            f"component {index}: {a} != {b}")

    def test_matmul_both_gradients_and_bias_hand_calculated(self):
        a = Tensor(range(1, 7), (2, 3))
        b = Tensor([1, 2, 0, 1, 2, 0], (3, 2))
        bias = Tensor([1, -1], (2,))
        loss = (a @ b + bias).sum()
        loss.backward()
        self.assertEqual((loss.data, loss.grad), ((40,), (1,)))
        self.assertEqual(a.grad, (3, 1, 2, 3, 1, 2))
        self.assertEqual(b.grad, (5, 5, 7, 7, 9, 9))
        self.assertEqual(bias.grad, (2, 2))

    def test_reduces_both_broadcast_axes_and_scalar(self):
        column = Tensor([2, 3], (2, 1))
        row = Tensor([4, 5, 6], (3,))
        scale = Tensor(2)
        (scale * (column * row + row)).sum().backward()
        self.assertEqual(column.grad, (30, 30))
        self.assertEqual(row.grad, (14, 14, 14))
        self.assertEqual(scale.grad, (105,))

    def test_gradients_match_independent_centered_difference(self):
        a, b, bias = fixture(2, 3, 2)
        values = [list(flat(a)), list(flat(b)), bias[:]]

        def independent_loss():
            left, right, shift = values
            left = [left[:3], left[3:]]
            right = [right[i:i + 2] for i in range(0, 6, 2)]
            return squared_loss(affine(left, right, shift))

        tensors = [Tensor(data, shape) for data, shape in zip(values, [(2, 3), (3, 2), (2,)])]
        left, right, shift = tensors
        out = left @ right + shift
        (out * out).sum().backward()
        h = 1e-5
        for tensor, data in zip(tensors, values):
            reference = []
            for i, value in enumerate(data):
                data[i] = value + h
                high = independent_loss()
                data[i] = value - h
                low = independent_loss()
                data[i] = value
                reference.append((high - low) / (2 * h))
            self.assert_near(tensor.grad, reference)

    def test_shared_edges_replaced_on_repeat_and_unreached_retained(self):
        x = Tensor(2)
        u = x * x
        y = 3 * u + u * u
        other = Tensor(4)
        (other * other).backward()
        for _ in range(2):
            y.backward()
            self.assertEqual((y.data, u.grad, x.grad, other.grad), ((28,), (11,), (44,), (8,)))
        u.backward()
        self.assertEqual((u.grad, x.grad, y.grad, other.grad), ((1,), (4,), (1,), (8,)))

    def test_rank_zero_agrees_with_scalar_value_on_shared_operands(self):
        def expression(x, y):
            return (x * y + x) * (y + x * x)

        x, y = Value(2), Value(-3)
        scalar = expression(x, y)
        a, b = Tensor(2), Tensor(-3)
        tensor = expression(a, b)
        for _ in range(2):
            scalar.backward()
            tensor.backward()
            expected = (-4.0, -18.0, -2.0)
            self.assertEqual((scalar.data, x.grad, y.grad), expected)
            self.assertEqual((tensor.data, a.grad, b.grad), tuple((v,) for v in expected))

    def test_shared_non_scalar_node_and_two_matmul_edges(self):
        matrix = Tensor([1, 2, 3, 4], (2, 2))
        (matrix @ matrix).sum().backward()
        self.assertEqual(matrix.grad, (7, 11, 9, 13))

    def test_backward_validation_and_atomic_failure(self):
        x = Tensor(0)
        good = x * 10
        good.backward()
        dangerous = (x * 1e308) * 2
        with self.assertRaises(FloatingPointError):
            dangerous.backward()
        with self.assertRaises(ValueError):
            (Tensor([1], (1,)) + x).backward()
        self.assertEqual((x.grad, good.grad, dangerous.grad), ((10,), (1,), (0,)))

    def test_deep_graph_without_recursion(self):
        x = Tensor(2)
        y = x
        for _ in range(1_500):
            y = y + 1
        y.backward()
        self.assertEqual(x.grad, (1,))
