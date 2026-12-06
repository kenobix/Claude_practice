"""Adapter from the frozen test fixture to the runtime API."""

from dataclasses import replace

from runtime import Linear, Relu, Weights, quantize
from tests.reference import flatten


STAGES = ("hidden1", "relu1", "hidden2", "relu2", "logits")


def model(layers):
    nodes = []
    source = "x"
    for i, (rows, bias) in enumerate(layers):
        name = STAGES[i * 2]
        weights = Weights.from_floats(len(rows), len(rows[0]), flatten(rows))
        nodes.append(Linear.from_floats(name, source, weights, bias))
        if i < len(layers) - 1:
            source = STAGES[i * 2 + 1]
            nodes.append(Relu(source, name))
    return nodes


def packed_model(layers):
    return [replace(node, weights=quantize(node.weights)) if isinstance(node, Linear) else node
            for node in model(layers)]
