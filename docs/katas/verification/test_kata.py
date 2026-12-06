from dataclasses import replace
import importlib
import os
import unittest

from kata import State

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_expected_transitions_and_crash(self):
        start = State()
        self.assertEqual(dict(impl.successors(start)),
                         {"write": State(written=True), "crash": State(phase="stopped")})
        wrote = State(written=True)
        self.assertEqual(set(dict(impl.successors(wrote))), {"sync", "crash"})
        synced = State(written=True, durable=True)
        ack = dict(impl.successors(synced))["ack"]
        self.assertEqual(ack, State(written=True, durable=True, acknowledged=True))
        stopped = dict(impl.successors(ack))["crash"]
        self.assertEqual(dict(impl.successors(stopped))["reopen"], replace(ack, phase="recovered"))

    def test_normal_model_and_early_ack_counterexample(self):
        self.assertIsNone(impl.counterexample(impl.successors))

        def mutant(state):
            yield from impl.successors(state)
            if state.written and not state.durable and state.phase == "running":
                yield "early_ack", replace(state, acknowledged=True)

        self.assertFalse(impl.invariant(State(written=True, acknowledged=True)))
        self.assertEqual(impl.counterexample(mutant), ("write", "early_ack"))

    def test_exploration_deduplicates_states_and_returns_shortest(self):
        calls = []

        def cyclic(state):
            calls.append(state)
            yield "retry", state
            if state == State():
                yield "write", State(written=True)
                yield "crash", State(phase="stopped")
            elif state.phase == "stopped":
                yield "invalid", State(acknowledged=True, phase="recovered")
            elif state.written and not state.durable:
                yield "sync", State(written=True, durable=True)
            elif state.durable and state.phase == "running":
                yield "invalid", State(acknowledged=True)

        self.assertEqual(impl.counterexample(cyclic), ("crash", "invalid"))
        self.assertEqual(len(calls), len(set(calls)))
