import unittest

from runtime import BufferStats, Linear, Relu, Weights, compile_graph
from tests.reference import BATCHES, WIDTHS, fixture, flatten
from tests.test_runtime import model


class BufferTests(unittest.TestCase):
    def test_fanout_preserves_late_reader(self):
        identity = Weights.from_floats(2, 2, [1., 0., 0., 1.])
        nodes = [Linear.from_floats("hidden", "x", identity, [0., 0.]),
                 Relu("positive", "hidden"),
                 Linear.from_floats("early", "positive", identity, [0., 0.]),
                 Linear.from_floats("late", "hidden", identity, [0., 0.])]
        outputs = ["late", "early"]
        reuse = compile_graph(1, 2, nodes, outputs)
        inputs = [-2., 3.]
        expected = {"late": (-2., 3.), "early": (0., 3.)}
        self.assertEqual(reuse.run(inputs), expected)
        self.assertEqual(reuse.run(inputs), compile_graph(1, 2, nodes, outputs, reuse=False).run(inputs))
        self.assertEqual(reuse.stats, BufferStats(3, 24, 24))

    def test_output_is_pinned_and_returned_values_are_independent(self):
        nodes = [Relu("r1", "x"), Relu("r2", "r1"), Relu("out", "r2")]
        plan = compile_graph(1, 2, nodes, ["x", "out"])
        original = plan.run([-3., 7.])
        self.assertEqual(original, {"x": (-3., 7.), "out": (0., 7.)})
        self.assertEqual(plan.run([-1., 2.]), {"x": (-1., 2.), "out": (0., 2.)})
        self.assertEqual(original, {"x": (-3., 7.), "out": (0., 7.)})
        self.assertEqual(plan.stats, BufferStats(3, 24, 24))

    def test_reuse_reduces_fixed_mlp_allocations_and_accounts_for_pool(self):
        for batch in BATCHES:
            inputs, layers = fixture(batch)
            fast = compile_graph(batch, WIDTHS[0], model(layers), ["logits"])
            plain = compile_graph(batch, WIDTHS[0], model(layers), ["logits"], reuse=False)
            self.assertEqual(fast.run(flatten(inputs)), plain.run(flatten(inputs)))
            self.assertEqual(fast.stats, BufferStats(4, 256 * batch, 352 * batch))
            self.assertEqual(plain.stats, BufferStats(6, 256 * batch, 256 * batch))
            with self.assertRaisesRegex(ValueError, "capacity"):
                compile_graph(batch, WIDTHS[0], model(layers), ["logits"],
                              max_activation_bytes=352 * batch - 1)
            compile_graph(batch, WIDTHS[0], model(layers), ["logits"],
                          max_activation_bytes=352 * batch)
