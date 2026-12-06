import math
import unittest

from autodiff_lab.tensor_demo import train
from reference import training_reference


class TrainingTests(unittest.TestCase):
    def test_every_state_matches_independent_gradient_updates(self):
        expected, actual = training_reference(), train()
        for i, (reference, state) in enumerate(zip(expected, actual, strict=True)):
            loss, weights, bias = state
            other_loss, other_weights, other_bias = reference
            with self.subTest(step=i):
                for value, target in zip((loss, *weights, bias), (other_loss, *other_weights, other_bias)):
                    self.assertTrue(math.isclose(value, target, abs_tol=1e-6, rel_tol=1e-5),
                                    f"{value} != {target}")
        self.assertEqual(len(actual), 61)
        self.assertLess(actual[-1][0], actual[0][0])
