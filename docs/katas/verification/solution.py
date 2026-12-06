from collections import deque
from dataclasses import replace

from kata import State


def successors(state):
    if state.phase == "running":
        if not state.written:
            yield "write", replace(state, written=True)
        if state.written and not state.durable:
            yield "sync", replace(state, durable=True)
        if state.durable and not state.acknowledged:
            yield "ack", replace(state, acknowledged=True)
        yield "crash", replace(state, phase="stopped", written=state.durable)
    elif state.phase == "stopped":
        yield "reopen", replace(state, phase="recovered")


def invariant(state):
    return not state.acknowledged or state.durable


def counterexample(transitions):
    start = State()
    queue = deque([(start, ())])
    visited = {start}
    while queue:
        current, trace = queue.popleft()
        if not invariant(current):
            return trace
        for action, target in transitions(current):
            if target not in visited:
                visited.add(target)
                queue.append((target, (*trace, action)))
    return None
