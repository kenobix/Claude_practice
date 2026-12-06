from array import array
import math
import unittest

from runtime import Linear, QuantizedWeights, Relu, Weights, compile_graph
from tests.reference import ATOL, BATCHES, RTOL, WIDTHS, fixture, flatten, forward
from tests.workload import STAGES, model


def assert_close(test, outputs, references):
    test.assertEqual(len(outputs), len(references))
    for actual, expected in zip(outputs, references, strict=True):
        test.assertEqual(len(actual), len(expected))
        for a, b in zip(actual, expected, strict=True):
            test.assertLessEqual(abs(a - b), ATOL + abs(b) * RTOL)


class RuntimeTests(unittest.TestCase):
    def test_hand_calculated_graph_and_output_order(self):
        weights = Weights.from_floats(2, 2, [2., -1., 1., 1.])
        nodes = [Relu("a", "h"), Linear.from_floats("h", "x", weights, [1., -1.])]
        plan = compile_graph(2, 2, nodes, ["a", "x", "h"])
        result = plan.run([1., 3., -2., 1.])
        self.assertEqual(list(result), ["a", "x", "h"])
        self.assertEqual(result, {"a": (0., 3., 0., 0.), "x": (1., 3., -2., 1.),
                                  "h": (0., 3., -4., -2.)})
        self.assertEqual(math.copysign(1., plan.run([-0., 0., -0., 0.])["a"][-1]), 1.)

    def test_independent_reference_at_every_stage(self):
        for batch in BATCHES:
            with self.subTest(batch=batch):
                inputs, layers = fixture(batch)
                plan = compile_graph(batch, WIDTHS[0], model(layers)[::-1], STAGES)
                self.assertEqual(tuple(step.node.name for step in plan.steps), STAGES)
                outputs = plan.run(flatten(inputs))
                assert_close(self, outputs.values(), list(map(flatten, forward(inputs, layers))))

    def test_graph_rejections(self):
        cases = [
            (None, ["a"], "lists or tuples"),
            ([Relu("a", "missing")], ["a"], "unknown input"),
            ([Relu("a", "a")], ["a"], "cycle"),
            ([Relu("a", "b"), Relu("b", "a")], ["b"], "cycle"),
            ([Relu("x", "x")], ["x"], "reserved"),
            ([Relu("a", "x"), Relu("a", "x")], ["a"], "duplicate"),
            ([Relu("a", "x")], ["missing"], "unknown"),
            ([Relu("a", "x")], ["a", "a"], "duplicate"),
            ([Relu("a", "x")], [], "number"),
            ([Relu(" ", "x")], ["x"], "identifier"),
            ([Relu("a", "x"), Relu("b", "x")], ["b"], "does not contribute"),
            ([object()], ["a"], "Linear or Relu"),
        ]
        for nodes, outputs, reason in cases:
            with self.subTest(nodes=nodes, outputs=outputs), self.assertRaisesRegex(ValueError, reason):
                compile_graph(1, 1, nodes, outputs)

    def test_shapes_and_caps(self):
        weights = Weights.from_floats(1, 2, [1., 1.])
        nodes = [Linear.from_floats("out", "x", weights, [0.])]
        for batch, width in [(0, 2), (65, 2), (True, 2), (1, 1025), (1, 1)]:
            with self.subTest(batch=batch, width=width), self.assertRaises(ValueError):
                compile_graph(batch, width, nodes, ["out"])
        for cap in ("max_activation_bytes", "max_parameter_bytes"):
            compile_graph(1, 2, nodes, ["out"], **{cap: 12})
            with self.assertRaisesRegex(ValueError, "capacity exceeded"):
                compile_graph(1, 2, nodes, ["out"], **{cap: 11})
        with self.assertRaisesRegex(ValueError, "storage"):
            compile_graph(1, 2, [Linear("out", "x", weights, b"bad")], ["out"])

    def test_linear_rejects_invalid_weights_before_reading_bias(self):
        class UnreadableBias:
            def __len__(self):
                raise AssertionError("invalid weights should be rejected before reading bias")

        for weights, reason in (
            (object(), "packed weights"),
            (Weights(1025, 1, b""), "weight rows"),
            (QuantizedWeights(1, 0, b"", b""), "weight columns"),
        ):
            with self.subTest(weights=weights), self.assertRaisesRegex(ValueError, reason):
                Linear.from_floats("out", "x", weights, UnreadableBias())

    def test_linear_accumulates_left_to_right_before_adding_bias(self):
        weights = Weights.from_floats(1, 3, [2.**60, 1., -(2.**60)])
        node = Linear.from_floats("out", "x", weights, [3.])
        plan = compile_graph(1, 3, [node], ["out"])
        # The 1 is lost when added to 2**60 in binary64. The bias follows the sum.
        self.assertEqual(plan.run([1., 1., 1.]), {"out": (3.,)})

    def test_invalid_values_and_overflow_do_not_poison_next_run(self):
        weights = Weights.from_floats(1, 1, [2.])
        plan = compile_graph(1, 1, [Linear.from_floats("h", "x", weights, [0.])], ["h"])
        for inputs in (None, [], b"x", [1, 2], [None], [math.nan], [math.inf], [1e50],
                       {2: math.nan}, {2.}, frozenset([2.])):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                plan.run(inputs)
        with self.assertRaisesRegex(ValueError, "non-finite result"):
            plan.run([2e38])
        for inputs in ([2.], (2.,), array("f", [2.])):
            self.assertEqual(plan.run(inputs), {"h": (4.,)})
        for values in ({2: math.nan}, {2.}):
            with self.assertRaisesRegex(ValueError, "sized sequence"):
                Weights.from_floats(1, 1, values)
            with self.assertRaisesRegex(ValueError, "sized sequence"):
                Linear.from_floats("h", "x", weights, values)
        with self.assertRaises(ValueError):
            Weights.from_floats(1, 1, [math.nan])
