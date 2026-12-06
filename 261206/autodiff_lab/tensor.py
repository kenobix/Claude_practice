"""Dense rank-0 to rank-2 tensors with row-major float64 storage."""

from __future__ import annotations

from array import array
from collections.abc import Iterable, Iterator, Mapping
from itertools import islice, product
from math import isfinite, prod
from numbers import Real


def _finite_float(value: Real) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError("Tensor expects real numbers")
    result = float(value)
    if not isfinite(result):
        raise ValueError("Tensor expects finite numbers")
    return result


def _broadcast_shape(left: tuple[int, ...], right: tuple[int, ...]) -> tuple[int, ...]:
    rank = max(len(left), len(right))
    result = []
    for a, b in zip((1,) * (rank - len(left)) + left,
                    (1,) * (rank - len(right)) + right):
        if a != b and a != 1 and b != 1:
            raise ValueError("incompatible broadcast shapes")
        result.append(max(a, b))
    return tuple(result)


class Tensor:
    """A dense value with at most two axes and no mutable public data view."""

    __slots__ = ("_shape", "_stride", "_values", "_grad")

    def __init__(self, data: Real | Iterable[Real], shape: tuple[int, ...] = ()) -> None:
        if (not isinstance(shape, tuple) or len(shape) > 2
                or any(type(axis) is not int or axis <= 0 for axis in shape)):
            raise ValueError("shape must be a tuple of zero to two positive integers")
        if isinstance(data, Real):
            if shape:
                raise ValueError("non-scalar shapes require a flat data sequence")
            data = (data,)
        if isinstance(data, (str, bytes, bytearray, Mapping)):
            raise TypeError("Tensor expects a flat numeric iterable")
        size = prod(shape)
        values = array("d", map(_finite_float, islice(data, size + 1)))
        if len(values) != size:
            raise ValueError("data length does not match shape")
        self._shape = shape
        self._stride = tuple(prod(shape[i + 1:]) for i in range(len(shape)))
        self._values = values
        self._grad = (0.0,) * len(values)

    @property
    def shape(self) -> tuple[int, ...]:
        return self._shape

    @property
    def stride(self) -> tuple[int, ...]:
        return self._stride

    @property
    def data(self) -> tuple[float, ...]:
        return tuple(self._values)

    @property
    def grad(self) -> tuple[float, ...]:
        return self._grad

    @staticmethod
    def _coerce(value: Tensor | Real) -> Tensor:
        if isinstance(value, Tensor):
            return value
        if not isinstance(value, Real):
            raise TypeError("expected a Tensor or a real scalar")
        return Tensor(value)

    def _offsets(self, shape: tuple[int, ...]) -> Iterator[int]:
        """Map output coordinates, in row-major order, to input buffer offsets."""
        stride = (0,) * (len(shape) - len(self.shape)) + tuple(
            step if axis != 1 else 0 for axis, step in zip(self.shape, self.stride)
        )
        for index in product(*(range(axis) for axis in shape)):
            yield sum(i * step for i, step in zip(index, stride))

    def _elementwise(self, other: Tensor | Real, multiply: bool) -> Tensor:
        right = self._coerce(other)
        shape = _broadcast_shape(self.shape, right.shape)
        left_values = (self._values[i] for i in self._offsets(shape))
        right_values = (right._values[i] for i in right._offsets(shape))
        pairs = zip(left_values, right_values)
        values = (a * b for a, b in pairs) if multiply else (a + b for a, b in pairs)
        return Tensor(values, shape)

    def __add__(self, other: Tensor | Real) -> Tensor:
        return self._elementwise(other, multiply=False)

    __radd__ = __add__

    def __mul__(self, other: Tensor | Real) -> Tensor:
        return self._elementwise(other, multiply=True)

    __rmul__ = __mul__

    def sum(self) -> Tensor:
        return Tensor(sum(self._values))

    def __matmul__(self, other: Tensor) -> Tensor:
        if not isinstance(other, Tensor):
            raise TypeError("matmul expects a Tensor")
        if len(self.shape) != 2 or len(other.shape) != 2 or self.shape[1] != other.shape[0]:
            raise ValueError("matmul expects two compatible rank-2 tensors")
        rows, inner = self.shape
        cols = other.shape[1]
        return Tensor(
            (sum(self._values[i * inner + k] * other._values[k * cols + j]
                 for k in range(inner)) for i in range(rows) for j in range(cols)),
            (rows, cols),
        )
