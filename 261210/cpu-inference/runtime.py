"""A fixed-shape CPU inference runtime for Linear and ReLU graphs."""

from array import array
from collections.abc import Mapping, Set
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import islice
from math import isfinite


FLOAT_BYTES = 4
FLOAT_MAX = float.fromhex('0x1.fffffep127')
FLOAT_MIN_SUBNORMAL = 2.**-149
MAX_WIDTH = 1024
MAX_BATCH = 64
MAX_NODES = 128
MAX_BYTES = 8 * 1024 * 1024
INPUT = "x"

if array("f").itemsize != FLOAT_BYTES:
    raise RuntimeError("this runtime requires 32-bit array('f') storage")


def _bounded_size(value, maximum, label):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{label} must be an integer from 1 to {maximum}")


def _floats(values, size):
    if isinstance(values, (Mapping, Set, str, bytes, bytearray)):
        raise ValueError("expected a sized sequence of float32 values")
    try:
        count = len(values)
    except TypeError as exc:
        raise ValueError("expected a sized sequence of float32 values") from exc
    if count != size:
        raise ValueError(f"expected {size} float32 values")
    try:
        data = array("f", islice(values, size + 1))
    except (TypeError, OverflowError) as exc:
        raise ValueError("expected finite float32 values") from exc
    # Some Python conversion paths saturate to infinity instead of raising.
    if len(data) != size or not all(map(isfinite, data)):
        raise ValueError("expected finite float32 values")
    return data


def _float_view(data):
    return memoryview(data).cast("f")


@dataclass(frozen=True)
class Weights:
    rows: int
    columns: int
    data: bytes

    @classmethod
    def from_floats(cls, rows, columns, values):
        _bounded_size(rows, MAX_WIDTH, "weight rows")
        _bounded_size(columns, MAX_WIDTH, "weight columns")
        return cls(rows, columns, _floats(values, rows * columns).tobytes())

    @property
    def storage_bytes(self):
        return len(self.data)

    def _values(self):
        return _float_view(self.data)

    def _check(self):
        _bounded_size(self.rows, MAX_WIDTH, "weight rows")
        _bounded_size(self.columns, MAX_WIDTH, "weight columns")
        _check_float_data(self.data, self.rows * self.columns)


def _check_float_data(data, size):
    if type(data) is not bytes or len(data) != size * FLOAT_BYTES:
        raise ValueError("invalid float32 storage")
    if not all(map(isfinite, _float_view(data))):
        raise ValueError("expected finite float32 values")


@dataclass(frozen=True)
class QuantizedWeights:
    rows: int
    columns: int
    data: bytes
    scales: bytes

    @property
    def storage_bytes(self):
        return len(self.data) + len(self.scales)

    def _check(self):
        _bounded_size(self.rows, MAX_WIDTH, "weight rows")
        _bounded_size(self.columns, MAX_WIDTH, "weight columns")
        if type(self.data) is not bytes or len(self.data) != self.rows * self.columns:
            raise ValueError("invalid int8 storage")
        if 128 in self.data:
            raise ValueError("symmetric int8 weights cannot contain -128")
        _check_float_data(self.scales, self.rows)
        if any(scale <= 0 for scale in _float_view(self.scales)):
            raise ValueError("scale must be positive")

    def _values(self):
        codes = memoryview(self.data).cast("b")
        restored = array("f")
        for row, scale in enumerate(_float_view(self.scales)):
            start = row * self.columns
            restored.extend(min(FLOAT_MAX, max(-FLOAT_MAX, code * scale))
                            for code in codes[start:start + self.columns])
        return restored


def quantize(weights):
    """Encode each output channel with signed int8 weights and one float32 scale."""
    if type(weights) is not Weights:
        raise ValueError("expected float32 weights")
    weights._check()
    values = weights._values()
    codes = array("b")
    scales = array("f")
    for row in range(weights.rows):
        start = row * weights.columns
        channel = values[start:start + weights.columns]
        peak = max(map(abs, channel))
        scales.append(max(peak / 127, FLOAT_MIN_SUBNORMAL) if peak else 1.)
        scale = scales[-1]
        codes.extend(min(127, max(-127, round(value / scale))) for value in channel)
    return QuantizedWeights(weights.rows, weights.columns, codes.tobytes(), scales.tobytes())


@dataclass(frozen=True)
class Linear:
    name: str
    source: str
    weights: Weights | QuantizedWeights
    bias: bytes

    @classmethod
    def from_floats(cls, name, source, weights, bias):
        if type(weights) not in (Weights, QuantizedWeights):
            raise ValueError("expected packed weights")
        _bounded_size(weights.rows, MAX_WIDTH, "weight rows")
        _bounded_size(weights.columns, MAX_WIDTH, "weight columns")
        return cls(name, source, weights, _floats(bias, weights.rows).tobytes())


@dataclass(frozen=True)
class Relu:
    name: str
    source: str


def _validate_names(names):
    if not all(isinstance(name, str) and 1 <= len(name) <= 64
               and name.isidentifier() for name in names):
        raise ValueError("value names must be identifiers of at most 64 characters")


def _graph_order(nodes, outputs):
    if not isinstance(nodes, (list, tuple)) or not isinstance(outputs, (list, tuple)):
        raise ValueError("nodes and outputs must be lists or tuples")
    if not 1 <= len(nodes) <= MAX_NODES or not 1 <= len(outputs) <= len(nodes) + 1:
        raise ValueError("invalid number of nodes or outputs")
    if any(type(node) not in (Linear, Relu) for node in nodes):
        raise ValueError("expected Linear or Relu")
    _validate_names(outputs)
    _validate_names(name for node in nodes for name in (node.name, node.source))
    indexes = {node.name: index for index, node in enumerate(nodes)}
    if len(indexes) != len(nodes) or INPUT in indexes:
        raise ValueError("duplicate or reserved node name")
    consumers = {name: [] for name in indexes}
    consumers[INPUT] = []
    if len(set(outputs)) != len(outputs) or any(name not in consumers for name in outputs):
        raise ValueError("unknown or duplicate output")
    for index, node in enumerate(nodes):
        if node.source not in consumers:
            raise ValueError(f"unknown input {node.source}")
        consumers[node.source].append(index)

    ready = []
    for index in consumers[INPUT]:
        heappush(ready, index)
    ordered = []
    while ready:
        node = nodes[heappop(ready)]
        ordered.append(node)
        for index in consumers[node.name]:
            heappush(ready, index)
    # Each node has exactly one source, and every acyclic component must reach x.
    if len(ordered) != len(nodes):
        raise ValueError("cycle in graph")

    required = set(outputs)
    for node in reversed(ordered):
        if node.name not in required:
            raise ValueError(f"node {node.name} does not contribute to an output")
        required.add(node.source)
    return tuple(ordered)


def _output_widths(ordered, input_width, max_parameter_bytes):
    widths = {INPUT: input_width}
    parameter_bytes = 0
    for node in ordered:
        width = widths[node.source]
        if isinstance(node, Linear):
            if type(node.weights) not in (Weights, QuantizedWeights):
                raise ValueError("expected packed weights")
            node.weights._check()
            _check_float_data(node.bias, node.weights.rows)
            if node.weights.columns != width:
                raise ValueError(f"input width mismatch for {node.name}")
            width = node.weights.rows
            parameter_bytes += node.weights.storage_bytes + len(node.bias)
            if parameter_bytes > max_parameter_bytes:
                raise ValueError("parameter capacity exceeded")
        widths[node.name] = width
    return widths


def _linear(source, dest, batch, weight_values, bias_values, ins, outs):
    for row in range(batch):
        for out in range(outs):
            total = 0.
            for feature in range(ins):
                total += source[row * ins + feature] * weight_values[out * ins + feature]
            dest[row * outs + out] = total + bias_values[out]


def _relu(source, dest):
    for index, value in enumerate(source):
        dest[index] = max(0., value)


@dataclass(frozen=True)
class BufferStats:
    allocations: int
    peak_live_bytes: int
    peak_buffer_bytes: int


@dataclass(frozen=True)
class _Step:
    node: Linear | Relu
    size: int
    source_slot: int
    slot: int
    release_source: bool


def _plan_buffers(ordered, sizes, outputs, reuse, cap):
    last_use = {}
    for index, node in enumerate(ordered):
        last_use[node.source] = index
    for name in outputs:
        last_use[name] = len(ordered)

    free_by_size = {}
    slots = {INPUT: 0}
    allocations = 1
    live = held = sizes[INPUT] * FLOAT_BYTES
    peak_live = peak_held = live
    steps = []
    for index, node in enumerate(ordered):
        size = sizes[node.name]
        free = free_by_size.get(size)
        if free:
            slot = free.pop()
        else:
            slot = allocations
            allocations += 1
            held += size * FLOAT_BYTES
        if held > cap:
            raise ValueError("activation capacity exceeded")
        live += size * FLOAT_BYTES
        peak_live = max(peak_live, live)
        peak_held = max(peak_held, held)

        source_slot = slots[node.source]
        slots[node.name] = slot
        release = last_use[node.source] == index
        steps.append(_Step(node, size, source_slot, slot, release))
        if release:
            source_size = sizes[node.source]
            live -= source_size * FLOAT_BYTES
            if reuse:
                free_by_size.setdefault(source_size, []).append(source_slot)
            else:
                held -= source_size * FLOAT_BYTES
    return tuple(steps), tuple(slots[name] for name in outputs), BufferStats(
        allocations, peak_live, peak_held)


@dataclass(frozen=True)
class Plan:
    batch: int
    input_width: int
    steps: tuple[_Step, ...]
    outputs: tuple[str, ...]
    output_slots: tuple[int, ...]
    reuse: bool
    stats: BufferStats

    def run(self, inputs):
        """Return flat, immutable float32 values for each declared output."""
        return self._run(inputs, _linear, _relu)

    def _run(self, inputs, linear, relu):
        buffers = {0: _floats(inputs, self.batch * self.input_width)}
        for step in self.steps:
            node = step.node
            dest = buffers.get(step.slot)
            if dest is None:
                dest = buffers[step.slot] = array("f", [0.]) * step.size
            source = buffers[step.source_slot]
            if isinstance(node, Linear):
                weights = node.weights
                linear(source, dest, self.batch, weights._values(), _float_view(node.bias),
                       weights.columns, weights.rows)
            else:
                relu(source, dest)
            if not all(map(isfinite, dest)):
                raise ValueError(f"non-finite result at {node.name}")
            if step.release_source and not self.reuse:
                del buffers[step.source_slot]
            # Drop the local references as well, before the next destination allocation.
            del source, dest
        return {name: tuple(buffers[slot]) for name, slot in
                zip(self.outputs, self.output_slots, strict=True)}


def compile_graph(batch, input_width, nodes, outputs, *, reuse=True,
                  max_activation_bytes=MAX_BYTES, max_parameter_bytes=MAX_BYTES):
    """Check the graph and compute its slot schedule without allocating activations."""
    _bounded_size(batch, MAX_BATCH, "batch")
    _bounded_size(input_width, MAX_WIDTH, "input width")
    _bounded_size(max_activation_bytes, MAX_BYTES, "activation cap")
    _bounded_size(max_parameter_bytes, MAX_BYTES, "parameter cap")
    if type(reuse) is not bool:
        raise ValueError("reuse must be a bool")
    ordered = _graph_order(nodes, outputs)
    outputs = tuple(outputs)
    widths = _output_widths(ordered, input_width, max_parameter_bytes)
    sizes = {name: batch * width for name, width in widths.items()}
    steps, slots, stats = _plan_buffers(ordered, sizes, outputs, reuse, max_activation_bytes)
    return Plan(batch, input_width, steps, outputs, slots, reuse, stats)
