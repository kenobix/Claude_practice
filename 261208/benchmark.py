"""Run the WSL2 CPU benchmark in a new output directory."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

BLOCKS = 100
NEW_PER_BLOCK = 998


def line(value):
    return json.dumps(value, separators=(",", ":")) + "\n"


def make_fixture(source, expected):
    with source.open("x", encoding="utf-8") as events, expected.open("x", encoding="utf-8") as rows:
        for block in range(BLOCKS):
            start = block * 10
            by_key = {}
            for index in reversed(range(NEW_PER_BLOCK)):
                key = f"k{(block + index) % 1000:04d}"
                tick = start + index % 10
                value = block - index
                record = dict(kind="event", event_id=f"{block}:{index}", key=key, event_time=tick, value=value)
                by_key[key] = value
                events.write(line(record))
            events.write(line(record))
            if block:
                events.write(line(dict(kind="event", event_id=f"late:{block}", key="k0000",
                                       event_time=start - 1, value=99)))
            else:
                events.write(line(record))
            events.write(line(dict(kind="watermark", time=start + 12)))
            for key, value in sorted(by_key.items()):
                rows.write(line(dict(window_start=start, window_end=start + 10, key=key, count=1, sum=value)))


def digest(path):
    with path.open("rb") as content:
        return file_digest(content, sha256).hexdigest()


def run_timed(command, output, diagnostics, timeout):
    # GNU time wraps a child. Terminate the session's process group on timeout.
    with subprocess.Popen(command, stdout=output, stderr=diagnostics, start_new_session=True) as process:
        try:
            returncode = process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise
    if returncode:
        raise subprocess.CalledProcessError(returncode, command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for fixture, raw results and RSS")
    args = parser.parse_args()
    directory = args.output.resolve()
    directory.mkdir(mode=0o700)
    source, expected = directory / "input.jsonl", directory / "expected.jsonl"
    make_fixture(source, expected)
    counts = dict(accepted=99_800, duplicate=101, conflict=0, late=99, capacity=0,
                  invalid=0, watermark=100, watermark_regression=0)
    cmd = [sys.executable, "-B", "-m", "stream_engine", "--width", "10", "--lateness", "2", str(source)]
    output_sha = digest(expected)
    measured = []
    for run in range(4):
        rss = directory / f"rss-{run}.txt"
        stdout = directory / f"output-{run}.jsonl"
        stderr = directory / f"diagnostics-{run}.json"
        with stdout.open("wb") as out, stderr.open("wb") as err:
            start = time.perf_counter()
            run_timed(["/usr/bin/time", "-f", "%M", "-o", str(rss), *cmd], out, err, timeout=30)
            elapsed = time.perf_counter() - start
        if digest(stdout) != output_sha or json.loads(stderr.read_text()) != counts:
            raise SystemExit(f"run {run}: output or diagnostics failed independent expectations")
        measured.append(dict(seconds=round(elapsed, 6), rss_kib=int(rss.read_text())))
    median = statistics.median(item["seconds"] for item in measured[1:])
    peak = max(item["rss_kib"] for item in measured)
    report = dict(python=sys.version.split()[0], input_sha256=digest(source), output_sha256=output_sha,
                  command=cmd, expected=counts, warmup=measured[0], runs=measured[1:],
                  median_seconds=median, peak_rss_kib=peak, passed=(median <= 5 and peak <= 128 * 1024))
    (directory / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
