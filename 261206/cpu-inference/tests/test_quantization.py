from dataclasses import replace
import unittest

from runtime import FLOAT_MAX, Linear, QuantizedWeights, Weights, compile_graph, quantize
from tests.reference import (BATCHES, MAX_QUANT_ERROR, MIN_TOP_MARGIN, WIDTHS,
                             encode_channel, fixture, flatten, forward, near_tie,
                             quantized_layers, ranking)
from tests.test_runtime import STAGES, assert_close, model


def packed_model(layers):
    return [replace(node, weights=quantize(node.weights)) if isinstance(node, Linear) else node
            for node in model(layers)]


class QuantizationTests(unittest.TestCase):
    def test_ties_endpoints_and_zero_scale(self):
        rows = [[127., -127., 0.5, 1.5, 2.5, -0.5, -1.5, -2.5], [0.] * 8]
        weights = quantize(Weights.from_floats(2, 8, flatten(rows)))
        self.assertEqual(list(memoryview(weights.data).cast("b")),
                         [127, -127, 0, 2, 2, 0, -2, -2] + [0] * 8)
        self.assertEqual(list(memoryview(weights.scales).cast("f")), [1., 1.])
        self.assertEqual(list(weights._values()), flatten([encode_channel(row)[2] for row in rows]))
        self.assertEqual(weights.storage_bytes, 24)

    def test_subnormal_scale_and_saturated_restore(self):
        rows = [[2.**-149, -2.**-149], [FLOAT_MAX, -FLOAT_MAX]]
        packed = quantize(Weights.from_floats(2, 2, flatten(rows)))
        expected = [encode_channel(row) for row in rows]
        self.assertEqual(list(memoryview(packed.data).cast("b")), flatten([row[0] for row in expected]))
        self.assertEqual(list(memoryview(packed.scales).cast("f")), [row[1] for row in expected])
        self.assertEqual(list(packed._values()), flatten(rows))
        self.assertEqual(list(packed._values()), flatten([row[2] for row in expected]))

    def test_all_fixed_channels_and_logits(self):
        for batch in BATCHES:
            inputs, layers = fixture(batch)
            nodes = model(layers)
            packed = packed_model(layers)
            weights = [node.weights for node in packed if isinstance(node, Linear)]
            for weight, (rows, _) in zip(weights, layers, strict=True):
                expected = [encode_channel(row) for row in rows]
                self.assertEqual(list(memoryview(weight.data).cast("b")), flatten([row[0] for row in expected]))
                self.assertEqual(list(memoryview(weight.scales).cast("f")), [row[1] for row in expected])
                self.assertEqual(list(weight._values()), flatten([row[2] for row in expected]))
            full_size = sum(node.weights.storage_bytes for node in nodes if isinstance(node, Linear))
            self.assertEqual(full_size, 7168)
            self.assertEqual(sum(w.storage_bytes for w in weights), 2080)

            result = compile_graph(batch, WIDTHS[0], packed, STAGES).run(flatten(inputs))
            assert_close(self, result.values(), list(map(flatten, forward(inputs, quantized_layers(layers)))))
            base = forward(inputs, layers)[-1]
            logits = result["logits"]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(logits, flatten(base), strict=True)),
                                 MAX_QUANT_ERROR)
            for row, full_row in enumerate(base):
                first, second, *_ = ranking(full_row)
                self.assertGreater(full_row[first] - full_row[second], MIN_TOP_MARGIN)
                self.assertEqual(ranking(logits[row * 8:(row + 1) * 8])[0], first)

    def test_near_tie_changes_ranking(self):
        inputs, layers = near_tie()
        base = forward(inputs, layers)[-1][0]
        result = compile_graph(1, 2, packed_model(layers), ["hidden1"]).run(flatten(inputs))["hidden1"]
        expected = forward(inputs, quantized_layers(layers))[-1][0]
        assert_close(self, [result], [expected])
        self.assertEqual(ranking(base), [0, 1])
        self.assertEqual(ranking(result), [1, 0])
        self.assertLess(abs(base[0] - base[1]), MIN_TOP_MARGIN)

    def test_rejects_invalid_codes_scales_and_lengths(self):
        valid = quantize(Weights.from_floats(1, 1, [5.]))
        node = Linear.from_floats("h", "x", valid, [0.])
        self.assertEqual(compile_graph(1, 1, [node], ["h"]).run([2.]), {"h": (10.,)})
        for weights in (replace(valid, data=b""),
                        replace(valid, data=bytes([128])),
                        replace(valid, scales=b""),
                        replace(valid, scales=bytes(4)),
                        QuantizedWeights(1, 2, valid.data, valid.scales)):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                compile_graph(1, 1, [replace(node, weights=weights)], ["h"])
