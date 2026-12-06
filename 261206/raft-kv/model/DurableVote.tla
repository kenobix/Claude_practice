------------------------------ MODULE DurableVote ------------------------------
EXTENDS Naturals, FiniteSets

CONSTANT ForgetVote
VARIABLES up, vote, granted, elected

Nodes == {"A", "B", "C"}
Empty == "none"
vars == <<up, vote, granted, elected>>

Init ==
    /\ up = Nodes
    /\ vote = [n \in Nodes |-> Empty]
    /\ granted = {}
    /\ elected = {}

Grant(v, c) ==
    /\ v \in up
    /\ vote[v] = Empty
    /\ vote' = [vote EXCEPT ![v] = c]
    /\ granted' = granted \cup {<<v, c>>}
    /\ UNCHANGED <<up, elected>>

Elect(c) ==
    /\ c \in up
    /\ c \notin elected
    /\ <<c, c>> \in granted
    /\ Cardinality({v \in Nodes : <<v, c>> \in granted}) >= 2
    /\ elected' = elected \cup {c}
    /\ UNCHANGED <<up, vote, granted>>

Stop(v) ==
    /\ v \in up
    /\ up' = up \ {v}
    /\ vote' = IF ForgetVote THEN [vote EXCEPT ![v] = Empty] ELSE vote
    /\ UNCHANGED <<granted, elected>>

Restart(v) ==
    /\ v \notin up
    /\ up' = up \cup {v}
    /\ UNCHANGED <<vote, granted, elected>>

Next ==
    (\E v, c \in Nodes : Grant(v, c))
    \/ (\E c \in Nodes : Elect(c))
    \/ (\E v \in Nodes : Stop(v) \/ Restart(v))

Spec == Init /\ [][Next]_vars

ElectionSafety == Cardinality(elected) <= 1
==============================================================================
