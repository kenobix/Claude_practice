"""Finite model of one append, sync, acknowledgement and crash."""
from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    written: bool = False
    durable: bool = False
    acknowledged: bool = False
    phase: str = "running"


def successors(state):
    """Yield (action, next_state) in write, sync, ack, crash, reopen order."""
    raise NotImplementedError("TODO: enumerate enabled state transitions")


def invariant(state):
    """Check whether an acknowledged write is durable."""
    raise NotImplementedError("TODO: write the safety invariant")


def counterexample(transitions):
    """Return the shortest tuple of failing actions, or None after full exploration."""
    raise NotImplementedError("TODO: breadth-first search over unique states")
