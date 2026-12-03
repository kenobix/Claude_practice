----------------------------- MODULE Examples -----------------------------
EXTENDS Durability

VARIABLES example, step

exampleVars == <<vars, example, step>>

Put(value) == [op |-> "PUT", value |-> value]
Delete == [op |-> "DELETE", value |-> NoValue]
Complete == <<"append", "sync", "publish", "ack">>
Recover == <<"stop", "restart">>

Schedules ==
    [empty         |-> Recover,
     overwrite     |-> <<"put1">> \o Complete \o <<"put2">> \o Complete \o Recover,
     delete        |-> <<"put1">> \o Complete \o <<"delete">> \o Complete \o Recover,
     beforeWrite   |-> <<"put1">> \o Complete \o <<"put2">> \o Recover,
     partialWrite  |-> <<"put1">> \o Complete \o <<"put2", "partial">> \o Recover,
     pendingLost   |-> <<"put1">> \o Complete \o <<"put2", "append">> \o Recover,
     pendingKept   |-> <<"put1">> \o Complete \o <<"put2", "append", "keep", "restart">>,
     pendingSynced |-> <<"put1">> \o Complete \o <<"put2", "append", "sync", "stop", "restart">>,
     corrupt       |-> <<"put1">> \o Complete \o <<"stop", "reject">>]

\* Independently derived sequences: observed ACKs, recovered sequence numbers, value, outcome.
Expected ==
    [empty         |-> << <<>>,     <<>>,     NoValue, "Recovered" >>,
     overwrite     |-> << <<1, 2>>, <<1, 2>>, "v2",    "Recovered" >>,
     delete        |-> << <<1, 2>>, <<1, 2>>, NoValue, "Recovered" >>,
     beforeWrite   |-> << <<1>>,    <<1>>,    "v1",    "Recovered" >>,
     partialWrite  |-> << <<1>>,    <<1>>,    "v1",    "Recovered" >>,
     pendingLost   |-> << <<1>>,    <<1>>,    "v1",    "Recovered" >>,
     pendingKept   |-> << <<1>>,    <<1, 2>>, "v2",    "Recovered" >>,
     pendingSynced |-> << <<1>>,    <<1, 2>>, "v2",    "Recovered" >>,
     corrupt       |-> << <<1>>,    <<>>,     NoValue, "Rejected"  >>]

Run(action) ==
    CASE action = "put1"    -> Request(Put("v1"))
      [] action = "put2"    -> Request(Put("v2"))
      [] action = "delete"  -> Request(Delete)
      [] action = "partial" -> PartialAppend
      [] action = "append"  -> AppendRecord
      [] action = "sync"    -> SyncLog
      [] action = "publish" -> PublishIndex
      [] action = "ack"     -> Acknowledge
      [] action = "stop"    -> Stop /\ readable' = synced
      [] action = "keep"    -> phase = "Appended" /\ Stop /\ readable' = written
      [] action = "restart" -> Restart
      [] action = "reject"  -> RejectCorruptSnapshot

ExamplesInit ==
    /\ Init
    /\ example \in DOMAIN Schedules
    /\ step = 1

ExamplesNext ==
    /\ UNCHANGED example
    /\ IF step <= Len(Schedules[example])
       THEN /\ Run(Schedules[example][step])
            /\ step' = step + 1
       ELSE UNCHANGED <<vars, step>>

ExampleEnded == step = Len(Schedules[example]) + 1

ExpectedExamples ==
    /\ (step = 1 => phase = "Idle" /\ index = NoValue /\ written = <<>>
                    /\ acknowledged = <<>> /\ recovered = <<>>)
    /\ (ExampleEnded => Expected[example] =
            <<acknowledged, SequenceNumbers(recovered), index, phase>>)

\* Each fixed schedule eventually takes its enabled test step.
ExamplesSpec == ExamplesInit /\ [][ExamplesNext]_exampleVars /\ WF_exampleVars(ExamplesNext)
ExamplesFinish == <>ExampleEnded
=============================================================================
