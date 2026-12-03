---------------------------- MODULE Durability ----------------------------
EXTENDS Naturals, Sequences

CONSTANTS Key, Values, MaxUpdates
VARIABLES phase, pending, written, synced, index, acknowledged, readable, recovered

vars == <<phase, pending, written, synced, index, acknowledged, readable, recovered>>

NoValue == "none"
NoRequest == [seq |-> 0, key |-> Key, op |-> "none", value |-> NoValue]
Operations == [op : {"PUT"}, value : Values] \cup {[op |-> "DELETE", value |-> NoValue]}
Records == [seq : 1..MaxUpdates, key : {Key}, op : {"PUT"}, value : Values]
           \cup [seq : 1..MaxUpdates, key : {Key}, op : {"DELETE"}, value : {NoValue}]
Running == {"Idle", "Requested", "Torn", "Appended", "Synced", "Published"}
AfterRecovery == {"Recovered", "DoneRecovered"}

ASSUME /\ NoValue \notin Values
       /\ MaxUpdates \in Nat

Init ==
    /\ phase = "Idle"
    /\ pending = NoRequest
    /\ written = <<>>
    /\ synced = <<>>
    /\ index = NoValue
    /\ acknowledged = <<>>
    /\ readable = <<>>
    /\ recovered = <<>>

Request(operation) ==
    /\ phase = "Idle"
    /\ Len(written) < MaxUpdates
    /\ pending' = [seq |-> Len(written) + 1, key |-> Key,
                   op |-> operation.op, value |-> operation.value]
    /\ phase' = "Requested"
    /\ UNCHANGED <<written, synced, index, acknowledged, readable, recovered>>

PartialAppend ==
    /\ phase = "Requested"
    /\ phase' = "Torn"
    /\ UNCHANGED <<pending, written, synced, index, acknowledged, readable, recovered>>

AppendRecord ==
    /\ phase \in {"Requested", "Torn"}
    /\ written' = Append(written, pending)
    /\ phase' = "Appended"
    /\ UNCHANGED <<pending, synced, index, acknowledged, readable, recovered>>

SyncLog ==
    /\ phase = "Appended"
    /\ synced' = written
    /\ phase' = "Synced"
    /\ UNCHANGED <<pending, written, index, acknowledged, readable, recovered>>

Apply(record) == IF record.op = "PUT" THEN record.value ELSE NoValue

PublishIndex ==
    /\ phase = "Synced"
    /\ index' = Apply(pending)
    /\ phase' = "Published"
    /\ UNCHANGED <<pending, written, synced, acknowledged, readable, recovered>>

Acknowledge ==
    /\ phase = "Published"
    /\ pending.seq = Len(acknowledged) + 1
    /\ acknowledged' = Append(acknowledged, pending.seq)
    /\ pending' = NoRequest
    /\ phase' = "Idle"
    /\ UNCHANGED <<written, synced, index, readable, recovered>>

StopAt(prefix) ==
    /\ phase \in Running
    /\ phase' = "Stopped"
    /\ pending' = NoRequest
    /\ index' = NoValue
    /\ readable' = prefix
    /\ UNCHANGED <<written, synced, acknowledged, recovered>>

Stop ==
    \/ StopAt(synced)
    \/ /\ phase = "Appended"
       /\ StopAt(written)

RECURSIVE ReplayFrom(_, _, _)
ReplayFrom(log, i, current) ==
    IF i > Len(log)
    THEN current
    ELSE ReplayFrom(log, i + 1, Apply(log[i]))

Restart ==
    /\ phase = "Stopped"
    /\ phase' = "Recovered"
    /\ recovered' = readable
    /\ index' = ReplayFrom(readable, 1, NoValue)
    /\ UNCHANGED <<pending, written, synced, acknowledged, readable>>

\* An injected corrupt snapshot is outside the successful-sync crash outcomes.
RejectCorruptSnapshot ==
    /\ phase = "Stopped"
    /\ phase' = "Rejected"
    /\ UNCHANGED <<pending, written, synced, index, acknowledged, readable, recovered>>

Finish ==
    /\ \/ /\ phase = "Idle"
          /\ Len(written) = MaxUpdates
          /\ phase' = "DoneRunning"
       \/ /\ phase = "Recovered"
          /\ phase' = "DoneRecovered"
       \/ /\ phase = "Rejected"
          /\ phase' = "DoneRejected"
    /\ UNCHANGED <<pending, written, synced, index, acknowledged, readable, recovered>>

Terminal ==
    /\ phase \in {"DoneRunning", "DoneRecovered", "DoneRejected"}
    /\ UNCHANGED vars

Next ==
    \/ \E operation \in Operations : Request(operation)
    \/ PartialAppend
    \/ AppendRecord
    \/ SyncLog
    \/ PublishIndex
    \/ Acknowledge
    \/ Stop
    \/ Restart
    \/ RejectCorruptSnapshot
    \/ Finish
    \/ Terminal

TypeOK ==
    /\ phase \in Running \cup {"Stopped", "Recovered", "Rejected",
                               "DoneRunning", "DoneRecovered", "DoneRejected"}
    /\ pending \in Records \cup {NoRequest}
    /\ \A log \in {written, synced, readable, recovered} :
           log \in Seq(Records) /\ Len(log) <= MaxUpdates
    /\ index \in Values \cup {NoValue}
    /\ acknowledged \in Seq(1..MaxUpdates)
    /\ Len(acknowledged) <= MaxUpdates

SequenceNumbers(log) == [i \in 1..Len(log) |-> log[i].seq]

IsPrefix(prefix, log) ==
    /\ Len(prefix) <= Len(log)
    /\ prefix = SubSeq(log, 1, Len(prefix))

Consecutive(n) == [i \in 1..n |-> i]

HistoriesOK ==
    /\ SequenceNumbers(written) = Consecutive(Len(written))
    /\ acknowledged = Consecutive(Len(acknowledged))
    /\ IsPrefix(synced, written)
    /\ IsPrefix(readable, written)
    /\ (phase \notin Running \cup {"DoneRunning"} =>
          /\ IsPrefix(synced, readable)
          /\ Len(readable) <= Len(synced) + 1)

AckPrefix ==
    phase \in AfterRecovery => IsPrefix(acknowledged, SequenceNumbers(recovered))

RecoveryOK ==
    /\ (phase \in AfterRecovery =>
          /\ recovered = readable
          /\ index = IF Len(recovered) = 0 THEN NoValue
                     ELSE IF recovered[Len(recovered)].op = "PUT"
                          THEN recovered[Len(recovered)].value ELSE NoValue)
    /\ (phase \in {"Rejected", "DoneRejected"} =>
          /\ recovered = <<>>
          /\ index = NoValue)

NoAckRecovery == ~(phase = "Recovered" /\ Len(acknowledged) > 0)
=============================================================================
