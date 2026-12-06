from itertools import count
import unittest

from autodiff_lab.tensor import Tensor
from reference import affine, fixture


def flat(rows):
    return tuple(value for row in rows for value in row)


class ForwardTests(unittest.TestCase):
    def test_row_major_shape_strides_and_copy(self):
        source = [1, 2, 3, 4, 5, 6]
        matrix = Tensor(source, (2, 3))
        source[0] = 999
        self.assertEqual((matrix.shape, matrix.stride, matrix.data),
                         ((2, 3), (3, 1), (1, 2, 3, 4, 5, 6)))
        self.assertEqual(Tensor([1], (1,)).stride, (1,))
        self.assertEqual(Tensor(1).stride, ())
        with self.assertRaises(AttributeError):
            matrix.data = (8,)

    def test_broadcast_and_sum_hand_calculated(self):
        column = Tensor([2, 3], (2, 1))
        row = Tensor([4, 5, 6], (3,))
        self.assertEqual((column + row).data, (6, 7, 8, 7, 8, 9))
        self.assertEqual((row + column).shape, (2, 3))
        self.assertEqual((2 * (column * row)).data, (16, 20, 24, 24, 30, 36))
        self.assertEqual((2 + row).data, (6, 7, 8))
        self.assertEqual(((column * row).sum().shape, (column * row).sum().data),
                         ((), (75,)))
        self.assertEqual((Tensor(1) + Tensor(2)).data, (3,))
        self.assertEqual((Tensor([1, 2], (2,)) + Tensor([3, 4], (2,))).data, (4, 6))

    def test_matmul_and_bias_manual_and_independent(self):
        matrix = Tensor(range(1, 7), (2, 3))
        product = matrix @ Tensor([1, 2, 0, 1, 2, 0], (3, 2))
        self.assertEqual(product.data, (7, 4, 16, 13))
        self.assertEqual((product + Tensor([1, -1], (2,))).sum().data, (40,))
        for m, n, p in [(1, 1, 1), (2, 3, 4), (3, 2, 1)]:
            with self.subTest(m=m, n=n, p=p):
                a, b, bias = fixture(m, n, p)
                actual = Tensor(flat(a), (m, n)) @ Tensor(flat(b), (n, p)) + Tensor(bias, (p,))
                self.assertEqual(actual.data, flat(affine(a, b, bias)))

    def test_reject_inputs_without_changing_operands(self):
        a = Tensor(range(1, 7), (2, 3))
        b = Tensor([1, 2], (2,))
        for shape in [(0,), (-1,), (True,), (1.0,), (1, 1, 1), [1]]:
            with self.subTest(shape=shape), self.assertRaises(ValueError):
                Tensor([1], shape)
        for invalid in [
            lambda: Tensor([], (1,)), lambda: Tensor([1], (2,)), lambda: Tensor(count(), (1,)),
            lambda: Tensor(1, (1,)), lambda: a + b, lambda: a * b,
            lambda: a @ b, lambda: a @ Tensor([1, 2], (2, 1)),
            lambda: Tensor(float("nan")), lambda: Tensor(1e308) * 2,
        ]:
            with self.assertRaises(ValueError):
                invalid()
        for invalid in [lambda: Tensor(True), lambda: Tensor(["1"]), lambda: Tensor(b"1"),
                        lambda: a @ 2, lambda: a * [1]]:
            with self.assertRaises(TypeError):
                invalid()
        self.assertEqual((a.data, a.grad, b.grad), ((1, 2, 3, 4, 5, 6), (0,) * 6, (0, 0)))
