"""Independent trace checker. Consumes plain records and imports no Raft implementation."""

from collections import defaultdict
from dataclasses import dataclass, field


NODES = ("A", "B", "C")


class TraceViolation(AssertionError):
    pass


@dataclass
class View:
    term: int = 0
    vote: str | None = None
    log: tuple = ()
    role: str | None = "follower"
    commit: int = 0
    applied: int = 0
    kv: dict = field(default_factory=dict)


def dictionary(commands):
    """Single-node reference state machine over plain (id, op, key, value)."""
    result = {}
    for _, operation, key, value in commands:
        if operation == "put":
            result[key] = value
        elif operation == "delete":
            result.pop(key, None)
        else:
            raise TraceViolation("unknown command")
    return result


class Audit:
    def __init__(self):
        self.views = {node: View() for node in NODES}
        self.sent = {}
        self.received = set()
        self.dropped = set()
        self.last_delivery = {}
        self.links_down = set()
        self.voted_for = {}
        self.votes_received = defaultdict(set)
        self.matched = {}
        self.elected = {}
        self.known_prefixes = {}
        self.certified = ()
        self.committed = {node: () for node in NODES}
        self.submissions = {}
        self.replies = set()
        self.position = 0

    def require(self, condition, explanation):
        if not condition:
            raise TraceViolation(f"trace record {self.position}: {explanation}")

    def check(self, trace, snapshots=None):
        previous = -1
        for self.position, event in enumerate(trace):
            self.require(event["time"] >= previous, "simulation clock regressed")
            previous = event["time"]
            handler = getattr(self, "_on_" + event["kind"], None)
            self.require(handler is not None or event["kind"] == "fault", "unknown trace event")
            if handler is not None:
                handler(event)
        if snapshots is not None:
            for node, snapshot in snapshots.items():
                self.require(vars(self.views[node]) == snapshot, f"trace disagrees with snapshot of {node}")
        return self.certified

    def _on_link(self, event):
        edge = event["node"], event["target"]
        if event["up"]:
            self.links_down.discard(edge)
        else:
            self.links_down.add(edge)

    def _on_heal(self, event):
        self.links_down.clear()

    def _on_stop(self, event):
        view = self.views[event["node"]]
        self.last_delivery.pop(event["node"], None)
        view.role = None
        view.commit = view.applied = 0
        view.kv = {}

    def _on_restart(self, event):
        view = self.views[event["node"]]
        self.require(view.role is None and (view.term, view.vote, view.log) ==
                     (event["term"], event["vote"], event["log"]), "restart changed stable storage")
        committed = self.committed[event["node"]]
        self.require(view.log[:len(committed)] == committed, "restart lost a committed prefix")
        view.role = "follower"

    def _on_save(self, event):
        node = event["node"]
        view = self.views[node]
        term, vote, log = event["term"], event["vote"], event["log"]
        self.require(view.role is not None and term >= view.term, "stopped node saved or term regressed")
        committed = self.committed[node]
        self.require(log[:len(committed)] == committed, "save overwrote a committed prefix")
        self.require(term > view.term or view.vote in (None, vote), "durable vote cleared in the same term")
        if vote is not None:
            prior = self.voted_for.setdefault((node, term), vote)
            self.require(prior == vote, "two durable votes by the same node in one term")
        if event["action"] == "local_append":
            self.require(view.role == "leader" and log[:-1] == view.log and log[-1][0] == term,
                         "nonleader append or leader overwrote the log")
            cmd = log[-1][1]
            self.require(self.submissions.get(cmd[0]) == (node, cmd), "append not backed by client request")
        elif event["action"] == "append":
            self._check_append_save(node, view.log, term, log)
        else:
            self.require(log == view.log, "non-log storage action changed a log")
        for index, entry in enumerate(log, 1):
            prefix = log[:index]
            key = (index, entry[0])
            self.require(self.known_prefixes.setdefault(key, prefix) == prefix, "log matching violated")
        view.term, view.vote, view.log = term, vote, log

    def _check_append_save(self, node, old, term, new):
        message = self.last_delivery.pop(node, None)
        self.require(message is not None and message["rpc"] == "Append",
                     "log repair without a delivered Append")
        sender_term, prev, anchor, incoming, _ = message["body"]
        self.require(sender_term == term and prev <= len(old)
                     and (old[prev - 1][0] if prev else 0) == anchor, "invalid repair anchor")
        offset = next((i for i, entry in enumerate(incoming)
                       if prev + i >= len(old) or old[prev + i][0] != entry[0]), len(incoming))
        self.require(offset < len(incoming) and new == old[:prev + offset] + incoming[offset:],
                     "log repair differs from the delivered suffix")

    def _on_candidate(self, event):
        node = event["node"]
        view = self.views[node]
        self.require(view.vote == node and view.term == event["term"], "campaign before durable self-vote")
        view.role = "candidate"

    def _on_leader(self, event):
        node, term = event["node"], event["term"]
        view = self.views[node]
        votes = self.votes_received[term, node] | {node}
        self.require(view.role == "candidate" and view.term == term and view.vote == node,
                     "election without current durable candidacy")
        self.require(len(votes) >= 2, "leader without a majority of distinct votes")
        self.require(term not in self.elected, "two elections in one term")
        self.require(view.log[:len(self.certified)] == self.certified, "leader lacks a certified prefix")
        self.elected[term] = node, view.log
        view.role = "leader"

    @staticmethod
    def _same_message(sent, received):
        return all(sent[k] == received[k] for k in ("node", "target", "rpc", "body", "reply_to"))

    def _on_send(self, event):
        number, rpc, body = event["number"], event["rpc"], event["body"]
        self.require(number not in self.sent, "message ID reused")
        sender = self.views[event["node"]]
        self.require(sender.role is not None and body[0] == sender.term, "invalid sender state")
        if rpc == "Vote":
            last_term = sender.log[-1][0] if sender.log else 0
            self.require(sender.role == "candidate" and body[1:] == (len(sender.log), last_term),
                         "vote request misrepresents candidate log")
        elif rpc == "Append":
            _, index, previous, suffix, commit = body
            self.require(sender.role == "leader" and 0 <= index <= len(sender.log)
                         and previous == (sender.log[index-1][0] if index else 0)
                         and sender.log[index:] == suffix and sender.commit == commit,
                         "append request misrepresents leader log or commit position")
        else:
            self._validate_reply(event, sender)
        self.sent[number] = event

    def _validate_reply(self, event, sender):
        request_id = event["reply_to"]
        self.require(request_id in self.received, "reply without received request")
        request = self.sent[request_id]
        self.require((event["node"], event["target"]) == (request["target"], request["node"]),
                     "reply reverses the wrong endpoints")
        body = event["body"]
        if event["rpc"] == "Voted":
            self.require(request["rpc"] == "Vote", "vote reply to different RPC")
            if body[1]:
                candidate_term, length, last = request["body"]
                current_last = sender.log[-1][0] if sender.log else 0
                fresh = last > current_last or (last == current_last and length >= len(sender.log))
                self.require(candidate_term == sender.term and fresh and sender.vote == event["target"],
                             "granted vote without freshness and durable record")
        else:
            self.require(event["rpc"] == "Appended" and request["rpc"] == "Append", "wrong RPC reply")
            term, prev, prev_term, entries, _ = request["body"]
            self.require(body[1:3] == (prev, prev + len(entries)), "append reply names wrong range")
            if body[3]:
                self.require(term == sender.term and len(sender.log) >= body[2]
                             and (prev == 0 or sender.log[prev-1][0] == prev_term)
                             and sender.log[prev:body[2]] == entries,
                             "acknowledged replication without the durable prefix")

    def _on_receive(self, event):
        number, node, target = event["number"], event["node"], event["target"]
        self.require(number in self.sent and number not in self.received and number not in self.dropped
                     and self._same_message(self.sent[number], event), "received unknown/changed message")
        self.received.add(number)
        self.last_delivery[target] = event
        view = self.views[target]
        self.require(view.role is not None and (node, target) not in self.links_down,
                     "delivered to an unavailable receiver")
        rpc, body = event["rpc"], event["body"]
        term = body[0]
        if term > view.term or (rpc == "Append" and term == view.term):
            view.role = "follower"
        if rpc == "Voted" and body[1]:
            self.votes_received[term, target].add(node)
        elif rpc == "Appended" and body[3]:
            key = target, term, node
            self.matched[key] = max(self.matched.get(key, 0), body[2])

    def _on_drop(self, event):
        number = event["number"]
        self.require(number in self.sent and number not in self.received and number not in self.dropped
                     and self._same_message(self.sent[number], event), "dropped unknown/changed message")
        self.dropped.add(number)

    def _on_commit(self, event):
        node, index, term, via = (event[name] for name in ("node", "index", "term", "via"))
        view = self.views[node]
        self.require(view.commit < index <= len(view.log) and term == view.term,
                     "invalid commit index or term")
        prefix = view.log[:index]
        if via is None:
            self.require(view.role == "leader" and self.elected.get(term, (None,))[0] == node,
                         "direct commit by nonleader")
            self.require(view.log[index - 1][0] == term, "direct commit of previous-term entry")
            replicas = {node} | {peer for peer in NODES if self.matched.get((node, term, peer), 0) >= index}
            self.require(len(replicas) >= 2, "direct commit without durable majority")
            common = min(len(self.certified), index)
            self.require(prefix[:common] == self.certified[:common], "committed prefixes conflict")
            if index > len(self.certified):
                self.certified = prefix
                for leader_term, (_, election_log) in self.elected.items():
                    if leader_term > term:
                        self.require(election_log[:index] == prefix, "later leader lacks certified prefix")
        else:
            self.require(via in self.received, "follower committed without receiving a leader message")
            message = self.sent[via]
            self.require(message["rpc"] == "Append" and message["target"] == node,
                         "follower commit cites wrong request")
            msg_term, prev, _, entries, advertised = message["body"]
            self.require(view.role == "follower" and msg_term == term and index <= min(advertised, prev + len(entries))
                         and self.certified[:index] == prefix, "follower committed beyond validated prefix")
        # This is observer history. A restarted replica legitimately forgets its local commit index.
        remembered = self.committed[node]
        common = min(index, len(remembered))
        self.require(prefix[:common] == remembered[:common], "node changed a formerly committed prefix")
        if index > len(remembered):
            self.committed[node] = prefix
        view.commit = index

    def _on_apply(self, event):
        view = self.views[event["node"]]
        index = event["index"]
        self.require(index == view.applied + 1 <= view.commit and view.log[index - 1] == event["entry"]
                     and index <= len(self.certified) and self.certified[index - 1] == event["entry"],
                     "apply outside the committed sequence")
        expected = dictionary(entry[1] for entry in view.log[:index])
        self.require(dict(event["kv"]) == expected, "state machine differs from dictionary")
        view.applied, view.kv = index, expected

    def _on_submit(self, event):
        cmd, node = event["command"], event["node"]
        self.require(event["accepted"] == (self.views[node].role == "leader"), "unexpected client admission")
        self.require(cmd[0] not in self.submissions, "client request repeated")
        self.submissions[cmd[0]] = node, cmd

    def _on_ack(self, event):
        request, node, index = (event[name] for name in ("request", "node", "index"))
        view = self.views[node]
        self.require(view.role == "leader" and 0 < index <= view.applied <= view.commit,
                     "success without prior commitment and application")
        cmd = view.log[index - 1][1]
        self.require(cmd[0] == request and self.submissions.get(request) == (node, cmd)
                     and request not in self.replies, "success does not match a unique original client request")
        self.replies.add(request)
