"""The graph stores each operand and its local derivative as a separate edge."""
from dataclasses import dataclass


@dataclass(eq=False)
class Node:
    value: float
    edges: tuple = ()

    def __add__(self, other):
        return Node(self.value + other.value, ((self, 1), (other, 1)))

    def __mul__(self, other):
        return Node(self.value * other.value, ((self, other.value), (other, self.value)))


def backward(root):
    """Return {reachable_node: gradient}, starting with gradient 1 at root."""
    raise NotImplementedError("TODO: graph order and gradient accumulation")
