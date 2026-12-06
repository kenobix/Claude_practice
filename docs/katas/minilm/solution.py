from math import exp, sqrt


def attention(query, keys, values):
    scale = sqrt(len(query))
    logits = [sum(q * k for q, k in zip(query, key)) / scale for key in keys]
    maximum = max(logits)
    weights = [exp(value - maximum) for value in logits]
    normalizer = sum(weights)
    return tuple(sum(weight * value for weight, value in zip(weights, column)) / normalizer
                 for column in zip(*values))


def forward(queries, keys, values):
    return [attention(query, keys[:i + 1], values[:i + 1])
            for i, query in enumerate(queries)]


class Cache:
    def __init__(self):
        self.keys = []
        self.values = []

    def step(self, query, key, value):
        self.keys.append(tuple(key))
        self.values.append(tuple(value))
        return attention(query, self.keys, self.values)
