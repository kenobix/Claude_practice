"""Check the TLC early-ack trace and emit the Go regression input."""

import argparse
import hashlib
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def counterexample(run_dir):
    errors = [
        line for line in (run_dir / "stdout.log").read_text().splitlines()
        if line.startswith("Error:")
    ]
    require((run_dir / "exit-code.txt").read_text().strip() == "12"
            and errors == ["Error: Invariant AckPrefix is violated.",
                           "Error: The behavior up to this point is:"],
            "TLC did not stop on AckPrefix")

    trace = json.loads((run_dir / "trace.json").read_text())["counterexample"]
    states = [state for _, state in trace["state"]]
    actions = [(before[0], action["name"], after[0])
               for before, action, after in trace["action"]]
    require(actions == [(1, "Request", 2), (2, "EarlyAcknowledge", 3),
                        (3, "StopAt", 4), (4, "Restart", 5)],
            "Unexpected counterexample actions")
    require([state["phase"] for state in states] ==
            ["Idle", "Requested", "Requested", "Stopped", "Recovered"],
            "Unexpected counterexample states")
    require(all(state["written"] == state["synced"] == state["readable"]
                == state["recovered"] == [] for state in states),
            "The counterexample must stop before writing any update")
    request = states[1]["pending"]
    seq = request["seq"]
    require(seq == 1 and states[2]["pending"] == request
            and [state["acknowledged"] for state in states] == [[], [], [seq], [seq], [seq]],
            "Expected a single observed early acknowledgement")

    model_inputs = {
        name: hashlib.sha256((run_dir / name).read_bytes()).hexdigest()
        for name in ("Durability.tla", "Mutant.cfg", "Mutant.tla")
    }
    digest = hashlib.sha256(json.dumps(model_inputs, sort_keys=True).encode()).hexdigest()
    return {
        "schema_version": 1,
        "model_sha": digest,
        "model_inputs": model_inputs,
        "db_sha": "e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa",
        "actions": [
            {"action": "request", "sequence": seq, "operation": request["op"],
             "key": request["key"], "value": request["value"]},
            {"action": "early_ack", "sequence": seq},
            {"action": "stop", "point": "before_write"},
            {"action": "restart"},
        ],
        "expected_prefixes": [[seq]],
        "actual_prefix": [record["seq"] for record in states[-1]["recovered"]],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(counterexample(args.run_dir), indent=2))
