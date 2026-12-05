import math
import unittest

from autodiff_lab import Value
from autodiff_lab.demo import XOR, initial_parameters, loss, predict, train

XOR_REFERENCE = (((0, 0), -1), ((0, 1), 1), ((1, 0), 1), ((1, 1), -1))


def central_difference(function, x):
    step = 1e-5
    return (function(x + step) - function(x - step)) / (2 * step)


class ScalarTests(unittest.TestCase):
    def assertGradientClose(self, actual, expected):
        self.assertTrue(
            math.isclose(actual, expected, rel_tol=1e-5, abs_tol=1e-7),
            f"gradient {actual} != {expected}",
        )

    def test_leaf_output_is_seeded(self):
        x = Value(2)
        self.assertEqual(x.grad, 0.0)
        x.backward()
        self.assertEqual(x.grad, 1.0)

    def test_diamond_and_repeated_operand(self):
        x = Value(2)
        shared = x * x
        output = 3 * shared + shared * shared
        output.backward()
        self.assertEqual(output.data, 28.0)
        self.assertEqual(shared.grad, 11.0)
        self.assertEqual(x.grad, 44.0)

    def test_edge_to_operand_of_another_operand(self):
        x = Value(3)
        inner = x * x
        output = x + inner
        output.backward()
        self.assertEqual(x.grad, 7.0)
        self.assertEqual(inner.grad, 1.0)

    def test_gradients_are_replaced_on_each_reachable_pass(self):
        x = Value(3)
        shared = x * x
        first = shared * 2
        second = shared + 1
        first.backward()
        self.assertEqual(x.grad, 12.0)
        first.backward()
        self.assertEqual(x.grad, 12.0)
        second.backward()
        self.assertEqual(x.grad, 6.0)
        self.assertEqual(first.grad, 1.0)
        self.assertEqual(shared.grad, 1.0)

    def test_primitives_against_plain_float_finite_differences(self):
        def expression(x, y):
            return -(x / y) + 4 / x + 2 - y + (5 - x) * (x + y)

        def reference(x, y):
            arithmetic = 2 - y - x / y + 4 / x + (5 - x) * (x + y)
            return math.tanh(arithmetic / 10)

        for a, b in ((1.2, 3.4), (-2.1, 2.0), (0.55, -2.5)):
            with self.subTest(x=a, y=b):
                x, y = Value(a), Value(b)
                result = (expression(x, y) / 10).tanh()
                result.backward()
                self.assertAlmostEqual(result.data, reference(a, b), places=14)
                self.assertGradientClose(x.grad, central_difference(lambda p: reference(p, b), a))
                self.assertGradientClose(y.grad, central_difference(lambda p: reference(a, p), b))

    def test_tanh_preserves_derivative_at_rounded_output(self):
        for data in (-20, 20):
            with self.subTest(data=data):
                x = Value(data)
                x.tanh().backward()
                expected = 1 / math.cosh(data) ** 2
                self.assertTrue(math.isclose(x.grad, expected, rel_tol=1e-14))

    def test_tanh_preserves_subnormal_derivative(self):
        x = Value(373)
        x.tanh().backward()
        # The derivative rounds to the smallest positive binary64 value.
        self.assertEqual(x.grad, math.ulp(0.0))

    def test_deep_chain_uses_no_python_recursion(self):
        x = Value(1)
        output = x
        for _ in range(3_000):
            output += 1
        output.backward()
        self.assertEqual(output.data, 3001.0)
        self.assertEqual(x.grad, 1.0)

    def test_invalid_values_and_division_by_zero(self):
        with self.assertRaises(TypeError):
            Value(1j)
        with self.assertRaises(ValueError):
            Value(math.inf)
        with self.assertRaises(ValueError):
            Value(math.nan)
        with self.assertRaises(ValueError):
            Value(1e308) * 2
        with self.assertRaises(ZeroDivisionError):
            Value(1) / Value(0)
        with self.assertRaises(AttributeError):
            Value(1).data = 2

    def test_nonfinite_backward_leaves_previous_gradients_intact(self):
        x = Value(0)
        y = Value(1e-310)
        (3 * x + y).backward()
        failed = x / y
        with self.assertRaises(FloatingPointError):
            failed.backward()
        self.assertEqual((x.grad, y.grad, failed.grad), (3.0, 1.0, 0.0))


class TrainingTests(unittest.TestCase):
    def test_demo_uses_the_fixed_truth_table(self):
        self.assertEqual(XOR, XOR_REFERENCE)

    def test_every_network_parameter_matches_independent_numeric_gradient(self):
        def float_loss(p):
            squared_errors = []
            for (a, b), target in XOR_REFERENCE:
                hidden = [
                    math.tanh(p[i] * a + p[i + 1] * b + p[i + 2])
                    for i in (0, 3, 6, 9)
                ]
                score = math.tanh(math.fsum(w * h for w, h in zip(p[12:16], hidden)) + p[16])
                squared_errors.append((score - target) ** 2)
            return math.fsum(squared_errors) / 4

        parameters = initial_parameters()
        result = loss(parameters)
        result.backward()
        data = [p.data for p in parameters]
        self.assertAlmostEqual(result.data, float_loss(data), places=14)
        for i, param in enumerate(parameters):
            def perturb(value):
                return float_loss(data[:i] + [value] + data[i + 1 :])

            with self.subTest(parameter=i):
                expected = central_difference(perturb, param.data)
                self.assertTrue(
                    math.isclose(param.grad, expected, rel_tol=1e-5, abs_tol=1e-7),
                    f"gradient {param.grad} != {expected}",
                )

    def test_train_fits_fixed_xor_table(self):
        initial_loss, parameters = train()
        final_loss = loss(parameters).data
        self.assertLess(final_loss, initial_loss)
        self.assertLessEqual(final_loss, 0.02)
        for inputs, target in XOR_REFERENCE:
            with self.subTest(inputs=inputs):
                self.assertGreater(predict(parameters, inputs).data * target, 0.0)


if __name__ == "__main__":
    unittest.main()
