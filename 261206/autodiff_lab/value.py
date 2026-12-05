"""Reverse-mode differentiation over a graph of real scalar operations."""

from __future__ import annotations

import math
from numbers import Real


class Value:
    """A forward value and its gradient from the most recent reachable backward pass."""

    __slots__ = ("_data", "_grad", "_edges")

    def __init__(self, data: Real) -> None:
        if not isinstance(data, Real):
            raise TypeError("Value expects a real number")
        self._data = float(data)
        if not math.isfinite(self._data):
            raise ValueError("Value expects a finite number")
        self._grad = 0.0
        self._edges: tuple[tuple[Value, float], ...] = ()

    @property
    def data(self) -> float:
        return self._data

    @property
    def grad(self) -> float:
        return self._grad

    @classmethod
    def _from_operation(cls, data: float, *edges: tuple[Value, float]) -> Value:
        result = cls(data)
        result._edges = edges
        return result

    @staticmethod
    def _coerce(value: Value | Real) -> Value:
        return value if isinstance(value, Value) else Value(value)

    def __add__(self, other: Value | Real) -> Value:
        other = self._coerce(other)
        return self._from_operation(self.data + other.data, (self, 1.0), (other, 1.0))

    __radd__ = __add__

    def __sub__(self, other: Value | Real) -> Value:
        other = self._coerce(other)
        return self._from_operation(self.data - other.data, (self, 1.0), (other, -1.0))

    def __rsub__(self, other: Real) -> Value:
        return self._coerce(other) - self

    def __mul__(self, other: Value | Real) -> Value:
        other = self._coerce(other)
        return self._from_operation(
            self.data * other.data, (self, other.data), (other, self.data)
        )

    __rmul__ = __mul__

    def __truediv__(self, other: Value | Real) -> Value:
        other = self._coerce(other)
        quotient = self.data / other.data
        return self._from_operation(
            quotient, (self, 1.0 / other.data), (other, -quotient / other.data)
        )

    def __rtruediv__(self, other: Real) -> Value:
        return self._coerce(other) / self

    def __neg__(self) -> Value:
        return self._from_operation(-self.data, (self, -1.0))

    def tanh(self) -> Value:
        # This form keeps the derivative when tanh(x) rounds to 1 or -1.
        tail_root = math.exp(-abs(self.data))
        tail = tail_root * tail_root
        derivative = (4.0 * tail_root) * tail_root / (1.0 + tail) ** 2
        return self._from_operation(math.tanh(self.data), (self, derivative))

    def _topological_order(self) -> list[Value]:
        """Visit operands before outputs, without recursion or duplicate nodes."""
        order = []
        seen = set()
        pending = [(self, False)]
        while pending:
            node, operands_visited = pending.pop()
            if operands_visited:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                pending.append((node, True))
                pending.extend((operand, False) for operand, _ in node._edges)
        return order

    def backward(self) -> None:
        """Seed this output with 1 and replace gradients of reachable nodes."""
        order = self._topological_order()
        gradients = {self: 1.0}
        for node in reversed(order):
            upstream = gradients[node]
            if not math.isfinite(upstream):
                raise FloatingPointError("backward produced a non-finite gradient")
            for operand, local in node._edges:
                # Keep both edges of operations such as x * x.
                gradients[operand] = gradients.get(operand, 0.0) + upstream * local

        for node in order:
            node._grad = gradients[node]
