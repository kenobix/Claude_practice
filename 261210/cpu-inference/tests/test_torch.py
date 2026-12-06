"""Opt-in check using the already installed CPU torch operations."""

import os
import unittest

from runtime import compile_graph
from tests.reference import BATCHES, WIDTHS, fixture, flatten
from tests.test_runtime import assert_close
from tests.workload import STAGES, model


@unittest.skipUnless(os.environ.get("RUN_CPU_TORCH") == "1", "set RUN_CPU_TORCH=1 in the existing environment")
class TorchTests(unittest.TestCase):
    def test_cpu_shapes_and_layers(self):
        import torch

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        options = {"device": "cpu", "dtype": torch.float32}
        for batch in BATCHES:
            inputs, layers = fixture(batch)
            actual = compile_graph(batch, WIDTHS[0], model(layers), STAGES).run(flatten(inputs))
            expected = []
            value = torch.tensor(inputs, **options)
            with torch.inference_mode():
                for i, (weights, bias) in enumerate(layers):
                    value = torch.nn.functional.linear(value, torch.tensor(weights, **options),
                                                       torch.tensor(bias, **options))
                    expected.append(value.flatten().tolist())
                    if i < len(layers) - 1:
                        value = torch.relu(value)
                        expected.append(value.flatten().tolist())
            assert_close(self, actual.values(), expected)
