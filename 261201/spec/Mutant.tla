------------------------------ MODULE Mutant ------------------------------
EXTENDS Durability

EarlyAcknowledge ==
    /\ phase = "Requested"
    /\ pending.seq = Len(acknowledged) + 1
    /\ acknowledged' = Append(acknowledged, pending.seq)
    /\ UNCHANGED <<phase, pending, written, synced, index, readable, recovered>>

MutantNext == Next \/ EarlyAcknowledge
=============================================================================
