"""Frozen synthetic workload and a reference independent of the runtime."""

import random
import struct


SEED = 389206
WIDTHS = (16, 32, 32, 8)
BATCHES = (1, 4)
ATOL, RTOL = 1e-5, 1e-4
MAX_QUANT_ERROR = 0.06
MIN_TOP_MARGIN = 0.12


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def fixture(batch):
    rng = random.Random(SEED)
    inputs = [[rng.randint(-32, 32) / 32 for _ in range(WIDTHS[0])]
              for _ in range(max(BATCHES))]
    layers = []
    for index, (inp, out) in enumerate(zip(WIDTHS, WIDTHS[1:])):
        weights = [[rng.randint(-64, 64) / 256 for _ in range(inp)]
                   for _ in range(out)]
        bias = [rng.randint(-8, 8) / 64 for _ in range(out)]
        if index == 2:
            bias[-1] += 2
        layers.append((weights, bias))
    return inputs[:batch], layers


def near_tie():
    return [[1., 0.]], [([[f32(0.501), 1.], [0.5, 1.]], [0., f32(0.0005)])]


def flatten(rows):
    return [value for row in rows for value in row]


def forward(inputs, layers):
    values = [[f32(value) for value in row] for row in inputs]
    stages = []
    for i, (weights, bias) in enumerate(layers):
        values = [[f32(sum(x * w for x, w in zip(row, channel, strict=True)) + b)
                   for channel, b in zip(weights, bias, strict=True)] for row in values]
        stages.append(values)
        if i < len(layers) - 1:
            values = [[max(0., x) for x in row] for row in values]
            stages.append(values)
    return stages


def encode_channel(values):
    """Independent nearest-even rounding using floor and parity, not round()."""
    import math

    peak = max(abs(f32(weight)) for weight in values)
    scale = f32(max(2**-149, peak / 127)) if peak else 1.
    codes = []
    for weight in map(f32, values):
        scaled = weight / scale
        lower = math.floor(scaled)
        fraction = scaled - lower
        if fraction > 0.5 or (fraction == 0.5 and lower % 2):
            lower += 1
        codes.append(max(-127, min(lower, 127)))
    max_float = f32(float.fromhex("0x1.fffffep127"))
    restored = [f32(math.copysign(min(abs(code * scale), max_float), code)) for code in codes]
    return codes, scale, restored


def quantized_layers(layers):
    return [([encode_channel(row)[-1] for row in rows], bias) for rows, bias in layers]


def ranking(row):
    return sorted(range(len(row)), key=lambda index: (-row[index], index))
