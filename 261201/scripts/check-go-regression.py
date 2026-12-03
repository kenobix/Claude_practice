"""Validate the required Go JSON events and the cause of the mutant failure."""

import argparse
import json
import re
from pathlib import Path

ENGINE = "github.com/kenobix/Claude_practice/261118/kv-engine/internal/engine"
TEST = "TestAckRecovery"


def check(run_dir, variant):
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    ending, status, ack = ("pass", 0, "[]") if variant == "normal" else ("fail", 1, "[1]")
    require(int((run_dir / "target.exit").read_text()) == status, "Unexpected go test exit code")
    events = [json.loads(line) for line in (run_dir / "target.jsonl").read_text().splitlines()]
    test_events = [event for event in events if event.get("Test")]
    target = [event for event in test_events if event.get("Package") == ENGINE and event["Test"] == TEST]
    lifecycle = [event["Action"] for event in target if event["Action"] != "output"]
    require(lifecycle == ["run", ending], f"Unexpected {TEST} events: {lifecycle}")
    require(target[0]["Action"] == "run" and target[-1]["Action"] == ending,
            f"{TEST} output must fall between run and {ending}")
    require(len(target) == len(test_events),
            "Unexpected tests or subtests in the targeted run")

    package_outcomes = [event["Action"] for event in events
                        if event.get("Package") == ENGINE and not event.get("Test")
                        and event["Action"] in {"pass", "fail", "skip"}]
    require(package_outcomes == [ending], f"Unexpected engine package result: {package_outcomes}")

    output = "\n".join(event.get("Output", "") for event in events)
    output += (run_dir / "target.stderr").read_text()
    require(not any(message in output.lower() for message in ("test timed out", "build failed")),
            "The targeted run timed out or failed to build")

    markers = []
    for event in target:
        if event["Action"] != "output":
            continue
        for line in event["Output"].splitlines():
            if line == f"=== RUN   {TEST}" or re.fullmatch(rf"--- {ending.upper()}: {TEST} \([0-9.]+s\)", line):
                continue
            marker = re.fullmatch(r"\s+ack_recovery_linux_test\.go:\d+: (ACK_.*)", line)
            require(marker is not None, f"Unexpected {TEST} output: {line!r}")
            markers.append(marker[1])
    expected = [
        f"ACK_RECOVERY_STOP: point=before_write signal=SIGKILL observed={ack}",
        "ACK_RECOVERY_REOPEN: sequence=0 value_present=false",
        f"{'ACK_RECOVERY_OK' if variant == 'normal' else 'ACK_PREFIX_MISSING'}: "
        f"observed={ack} recovered_sequence=0",
    ]
    require(markers == expected, f"Unexpected recovery diagnostics: {markers}")
    return f"{variant}: {ENGINE}/{TEST} run -> {ending}; exit={status}; {markers[-1]}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("normal", "mutant"))
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    try:
        print(check(args.run_dir, args.variant))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"V4 validation failed: {error}\n")
