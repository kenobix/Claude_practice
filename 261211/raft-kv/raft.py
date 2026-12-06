"""Three-node Raft with a deterministic event queue and crashable replicas."""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
import random
from typing import NamedTuple


NODES = ("A", "B", "C")
MAJORITY = 2
HEARTBEAT = 5
MAX_TICK = 2_000
MAX_EVENTS = 20_000


class Command(NamedTuple):
    request: str
    op: str
    key: str
    value: str | None


class Entry(NamedTuple):
    term: int
    command: Command


class Vote(NamedTuple):
    term: int
    last_index: int
    last_term: int


class Voted(NamedTuple):
    term: int
    granted: bool


class Append(NamedTuple):
    term: int
    prev_index: int
    prev_term: int
    entries: tuple[Entry, ...]
    leader_commit: int


class Appended(NamedTuple):
    term: int
    prev_index: int
    match_index: int
    ok: bool


RPC = Vote | Voted | Append | Appended


@dataclass(frozen=True)
class Message:
    number: int
    source: str
    target: str
    rpc: RPC
    reply_to: int | None = None


@dataclass(frozen=True)
class Durable:
    term: int = 0
    vote: str | None = None
    log: tuple[Entry, ...] = ()


@dataclass
class Volatile:
    role: str = "follower"
    timer: int = 0
    commit: int = 0
    applied: int = 0
    kv: dict[str, str] = field(default_factory=dict)
    pending: set[str] = field(default_factory=set)
    votes: set[str] = field(default_factory=set)
    next_index: dict[str, int] = field(default_factory=dict)
    match: dict[str, int] = field(default_factory=dict)


class SimulatedCrash(Exception):
    """Leave the event handler while retaining the last durable state."""


def term_at(log, index):
    return log[index - 1].term if index else 0


def log_is_current(log, vote):
    return (vote.last_term, vote.last_index) >= (term_at(log, len(log)), len(log))


class Cluster:
    def __init__(self, seed=391206):
        self.now = 0
        self.processed = 0
        self._running = False
        self.trace = []
        self._queue = []
        self._sequence = 0
        self._message_number = 0
        self._links_down = set()
        self._delays = {}
        self._drops = defaultdict(int)
        self._faults = set()
        self._requests = set()
        self._store = {node: Durable() for node in NODES}
        self._live = {node: Volatile() for node in NODES}
        self._network_rng = random.Random(seed)
        self._election_rng = {node: random.Random(seed * 3 + i) for i, node in enumerate(NODES)}
        for node in NODES:
            self._arm_election(node)

    def snapshot(self, node):
        """Observation for tests: log and local applied values, with no client read contract."""
        store = self._store[node]
        state = self._live.get(node)
        return {"term": store.term, "vote": store.vote, "log": store.log,
                "role": None if state is None else state.role,
                "commit": 0 if state is None else state.commit,
                "applied": 0 if state is None else state.applied,
                "kv": {} if state is None else dict(state.kv)}

    def _emit(self, kind, node=None, **details):
        self.trace.append({"time": self.now, "kind": kind, "node": node, **details})

    def _require_queue_space(self):
        if len(self._queue) >= MAX_EVENTS:
            raise RuntimeError("event queue limit exceeded")

    def _enqueue(self, when, action, *args):
        self._require_queue_space()
        self._sequence += 1
        heappush(self._queue, (when, self._sequence, action, args))
        return self._sequence

    def at(self, when, action, *args):
        """Queue a callable for virtual time when, in registration order."""
        if type(when) is not int or not self.now <= when <= MAX_TICK:
            raise ValueError("scheduled time is outside the simulation")
        if not callable(action):
            raise TypeError("scheduled action must be callable")
        self._enqueue(when, action, *args)

    def run(self, until):
        """Advance virtual time from outside the event loop."""
        if self._running:
            raise RuntimeError("cannot run the simulation from a scheduled action")
        if type(until) is not int or not self.now <= until <= MAX_TICK:
            raise ValueError("end time is outside the simulation")
        self._running = True
        try:
            while self._queue and self._queue[0][0] <= until:
                if self.processed >= MAX_EVENTS:
                    raise RuntimeError("event limit exceeded")
                self.now, _, action, args = heappop(self._queue)
                self.processed += 1
                try:
                    action(*args)
                except SimulatedCrash:
                    pass
            self.now = until
        finally:
            self._running = False

    @staticmethod
    def _check_node(node):
        if node not in NODES:
            raise ValueError("unknown node")

    def link(self, source, target, *, up):
        self._check_node(source)
        self._check_node(target)
        edge = (source, target)
        if up:
            self._links_down.discard(edge)
        else:
            self._links_down.add(edge)
        self._emit("link", source, target=target, up=up)

    def isolate(self, node):
        self._check_node(node)
        for peer in self._peers(node):
            self.link(node, peer, up=False)
            self.link(peer, node, up=False)

    def heal(self):
        self._links_down.clear()
        self._delays.clear()
        self._drops.clear()
        self._emit("heal")

    def set_delay(self, source, target, ticks):
        self._check_node(source)
        self._check_node(target)
        if type(ticks) is not int or not 1 <= ticks <= 100:
            raise ValueError("delay must be between 1 and 100")
        self._delays[source, target] = ticks

    def drop_next(self, source, target, rpc):
        self._check_node(source)
        self._check_node(target)
        if rpc not in (Vote, Voted, Append, Appended):
            raise ValueError("unknown RPC type")
        self._drops[source, target, rpc] += 1

    def stop(self, node):
        self._check_node(node)
        if self._live.pop(node, None) is not None:
            self._emit("stop", node)

    def restart(self, node):
        self._check_node(node)
        if node not in self._live:
            self._require_queue_space()
            self._live[node] = Volatile()
            store = self._store[node]
            self._emit("restart", node, term=store.term, vote=store.vote, log=store.log)
            self._arm_election(node)

    def crash_at(self, node, point, action):
        self._check_node(node)
        valid = (point in ("before_save", "after_save") and
                 action in ("election", "term", "vote", "append", "local_append"))
        if not (valid or (point, action) in (("before_apply", "apply"),
                                              ("before_ack", "ack"), ("after_ack", "ack"))):
            raise ValueError("unknown crash boundary")
        self._faults.add((node, point, action))

    def _fault(self, node, point, action):
        fault = (node, point, action)
        if fault in self._faults:
            self._faults.remove(fault)
            self._emit("fault", node, point=point, action=action)
            self.stop(node)
            raise SimulatedCrash

    def _save(self, node, new, action):
        self._fault(node, "before_save", action)
        self._store[node] = new
        self._emit("save", node, action=action, term=new.term, vote=new.vote, log=new.log)
        self._fault(node, "after_save", action)

    @staticmethod
    def _peers(node):
        return (peer for peer in NODES if peer != node)

    def _arm(self, node, delay, kind):
        token = self._sequence + 1
        self._live[node].timer = self._enqueue(self.now + delay, self._timer, node, token, kind)

    def _arm_election(self, node):
        delay = 18 + 6 * NODES.index(node) + self._election_rng[node].randrange(4)
        self._arm(node, delay, "election")

    def _timer(self, node, token, kind):
        state = self._live.get(node)
        if state is None or state.timer != token:
            return
        if kind == "election":
            self._campaign(node)
        else:
            self._broadcast(node)
            self._arm(node, HEARTBEAT, "heartbeat")

    def _send(self, source, target, rpc, reply_to=None):
        self._message_number += 1
        message = Message(self._message_number, source, target, rpc, reply_to)
        self._message_event("send", message)
        edge = (source, target)
        key = (source, target, type(rpc))
        if edge in self._links_down:
            self._message_event("drop", message, reason="link at send")
        elif self._drops.get(key, 0):
            self._drops[key] -= 1
            self._message_event("drop", message, reason="injected")
        else:
            delay = self._delays.get(edge)
            if delay is None:
                delay = self._network_rng.randint(1, 3)
            self._enqueue(self.now + delay, self._deliver, message)

    def _message_event(self, kind, message, **details):
        self._emit(kind, message.source, target=message.target, number=message.number,
                   rpc=type(message.rpc).__name__, body=tuple(message.rpc),
                   reply_to=message.reply_to, **details)

    def _deliver(self, message):
        source, node = message.source, message.target
        if node not in self._live or (source, node) in self._links_down:
            self._message_event("drop", message, reason="unavailable at delivery")
            return
        self._message_event("receive", message)
        rpc = message.rpc
        old = self._store[node]
        if rpc.term > old.term:
            self._save(node, replace(old, term=rpc.term, vote=None), "term")
            self._step_down(node)
        if isinstance(rpc, Vote):
            self._vote(node, message)
        elif isinstance(rpc, Append):
            self._append(node, message)
        elif rpc.term == self._store[node].term:
            if isinstance(rpc, Voted):
                self._voted(node, source, rpc)
            else:
                self._appended(node, source, rpc)

    def _step_down(self, node):
        state = self._live[node]
        if state.role == "leader":
            self._arm_election(node)
        state.role = "follower"
        state.pending.clear()

    def _campaign(self, node):
        old = self._store[node]
        saved = replace(old, term=old.term + 1, vote=node)
        self._save(node, saved, "election")
        state = self._live[node]
        state.role = "candidate"
        state.votes = {node}
        self._emit("candidate", node, term=saved.term)
        self._arm_election(node)
        request = Vote(saved.term, len(saved.log), term_at(saved.log, len(saved.log)))
        for peer in self._peers(node):
            self._send(node, peer, request)

    def _vote(self, node, message):
        rpc = message.rpc
        old = self._store[node]
        granted = (rpc.term == old.term and old.vote in (None, message.source)
                   and log_is_current(old.log, rpc))
        if granted:
            if old.vote is None:
                self._save(node, replace(old, vote=message.source), "vote")
            self._arm_election(node)
        self._send(node, message.source, Voted(old.term, granted), message.number)

    def _voted(self, node, peer, rpc):
        state = self._live[node]
        if state.role != "candidate" or not rpc.granted:
            return
        state.votes.add(peer)
        if len(state.votes) >= MAJORITY:
            store = self._store[node]
            state.role = "leader"
            state.next_index = {peer: len(store.log) + 1 for peer in self._peers(node)}
            state.match = {peer: 0 for peer in self._peers(node)}
            self._emit("leader", node, term=store.term)
            self._broadcast(node)
            self._arm(node, HEARTBEAT, "heartbeat")

    def _broadcast(self, node):
        for peer in self._peers(node):
            self._replicate(node, peer)

    def _replicate(self, node, peer):
        store, state = self._store[node], self._live[node]
        prefix = state.next_index[peer] - 1
        rpc = Append(store.term, prefix, term_at(store.log, prefix), store.log[prefix:], state.commit)
        self._send(node, peer, rpc)

    def _append(self, node, message):
        rpc = message.rpc
        store, state = self._store[node], self._live[node]
        accepted = False
        covered = rpc.prev_index + len(rpc.entries)
        if rpc.term == store.term:
            self._step_down(node)
            self._arm_election(node)
            accepted = (rpc.prev_index <= len(store.log)
                        and term_at(store.log, rpc.prev_index) == rpc.prev_term)
            if accepted:
                log = store.log
                for offset, entry in enumerate(rpc.entries, rpc.prev_index):
                    if offset == len(log) or log[offset].term != entry.term:
                        if offset < state.commit:
                            raise AssertionError("cannot overwrite the committed prefix")
                        log = (*log[:offset], *rpc.entries[offset - rpc.prev_index:])
                        self._save(node, replace(store, log=log), "append")
                        break
                self._commit(node, min(rpc.leader_commit, covered), via=message.number)
        self._send(node, message.source, Appended(store.term, rpc.prev_index, covered, accepted),
                   message.number)

    def _appended(self, node, peer, rpc):
        state = self._live[node]
        if state.role != "leader":
            return
        if rpc.ok:
            state.match[peer] = max(state.match[peer], rpc.match_index)
            state.next_index[peer] = state.match[peer] + 1
            self._advance_commit(node)
        elif rpc.prev_index == state.next_index[peer] - 1 and rpc.prev_index > state.match[peer]:
            state.next_index[peer] -= 1
            self._replicate(node, peer)

    def _advance_commit(self, node):
        store, state = self._store[node], self._live[node]
        matched = sorted((len(store.log), *state.match.values()), reverse=True)
        index = matched[MAJORITY - 1]
        if index > state.commit and term_at(store.log, index) == store.term:
            self._commit(node, index, via=None)

    def _commit(self, node, index, via):
        store, state = self._store[node], self._live[node]
        if index <= state.commit:
            return
        state.commit = index
        self._emit("commit", node, index=index, term=store.term, via=via)
        while state.applied < state.commit:
            self._fault(node, "before_apply", "apply")
            entry = store.log[state.applied]
            request, op, key, value = entry.command
            if op == "put":
                state.kv[key] = value
            else:
                state.kv.pop(key, None)
            state.applied += 1
            self._emit("apply", node, index=state.applied, entry=entry, kv=tuple(sorted(state.kv.items())))
            if state.role == "leader" and request in state.pending:
                self._fault(node, "before_ack", "ack")
                state.pending.remove(request)
                self._emit("ack", node, index=state.applied, request=request)
                self._fault(node, "after_ack", "ack")

    def submit(self, node, request, op, key, value=None):
        """Schedule one synthetic client request at the current virtual time."""
        self._check_node(node)
        # Use the string content for ID equality, even for str subclasses.
        request = str.__str__(request) if isinstance(request, str) else None
        if not request or request in self._requests:
            raise ValueError("request ID must be a new nonempty string")
        if not isinstance(key, str) or not key:
            raise ValueError("key must be a nonempty string")
        if not ((op == "put" and isinstance(value, str)) or (op == "delete" and value is None)):
            raise ValueError("expected put with a string value or delete without a value")
        self.at(self.now, self._submit, node, Command(request, op, key, value))
        self._requests.add(request)

    def _submit(self, node, command):
        state = self._live.get(node)
        accepted = state is not None and state.role == "leader"
        self._emit("submit", node, command=command, accepted=accepted)
        if accepted:
            store = self._store[node]
            log = (*store.log, Entry(store.term, command))
            self._save(node, replace(store, log=log), "local_append")
            state.pending.add(command.request)
            self._broadcast(node)
            self._advance_commit(node)
