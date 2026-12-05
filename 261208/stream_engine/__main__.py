"""Read JSON Lines and write finalized event-time windows."""
import argparse
from contextlib import nullcontext
import json
import sys

from .engine import Engine, Event

MAX_TIME = (1 << 63) - 1
MAX_LINE = 16 * 1024
MAX_LABEL = 128
MAX_WINDOWS = 4096
MAX_IDS = 65536
EVENT_FIELDS = {"kind", "event_id", "key", "event_time", "value"}
WATERMARK_FIELDS = {"kind", "time"}
STATUSES = (
    "accepted", "duplicate", "conflict", "late", "capacity", "invalid",
    "watermark", "watermark_regression",
)


def bounded_lines(source):
    read_limit = MAX_LINE + 2
    while chunk := source.readline(read_limit):
        if len(chunk) - chunk.endswith(b"\n") <= MAX_LINE:
            yield chunk
        else:
            while chunk and not chunk.endswith(b"\n"):
                chunk = source.readline(read_limit)
            yield None


def object_from_pairs(pairs):
    record = {}
    for name, value in pairs:
        if name in record:
            raise ValueError("duplicate JSON key")
        record[name] = value
    return record


def invalid_constant(_):
    raise ValueError("invalid JSON number")


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def label(value):
    return isinstance(value, str) and 0 < len(value.encode("utf-8")) <= MAX_LABEL


def decode(line):
    if line is None:
        return None
    try:
        row = json.loads(line.decode("utf-8"), object_pairs_hook=object_from_pairs,
                         parse_constant=invalid_constant)
        if not isinstance(row, dict):
            return None
        if (row.get("kind") == "event" and row.keys() == EVENT_FIELDS
                and label(row["event_id"]) and label(row["key"])
                and integer(row["event_time"], 0, MAX_TIME)
                and integer(row["value"], -MAX_TIME - 1, MAX_TIME)):
            return Event(row["event_id"], row["key"], row["event_time"], row["value"])
        if row.get("kind") == "watermark" and row.keys() == WATERMARK_FIELDS and integer(row["time"], 0, MAX_TIME):
            return row["time"]
    except (ValueError, RecursionError):
        return None
    return None


def write_rows(rows, output):
    for row in rows:
        output.write(json.dumps(row, separators=(",", ":")) + "\n")


def run(source, output, engine):
    counts = dict.fromkeys(STATUSES, 0)
    for line in bounded_lines(source):
        item = decode(line)
        if item is None:
            counts["invalid"] += 1
        elif isinstance(item, Event):
            counts[engine.submit(item)] += 1
        else:
            rows = engine.advance(item)
            if rows is None:
                counts["watermark_regression"] += 1
            else:
                counts["watermark"] += 1
                if rows:
                    write_rows(rows, output)
                    output.flush()
    write_rows(engine.finish(), output)
    output.flush()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", required=True, type=int, help="window width in seconds")
    parser.add_argument("--lateness", default=0, type=int, help="allowed lateness in seconds")
    parser.add_argument("input", nargs="?", help="UTF-8 JSONL file; omit or use - for stdin")
    args = parser.parse_args()
    if not integer(args.width, 1, MAX_TIME) or not integer(args.lateness, 0, MAX_TIME):
        parser.error("width must be in 1..2^63-1 and lateness in 0..2^63-1")
    engine = Engine(args.width, args.lateness, MAX_WINDOWS, MAX_IDS)
    try:
        source = nullcontext(sys.stdin.buffer) if args.input in (None, "-") else open(args.input, "rb")
        with source as stream:
            counts = run(stream, sys.stdout, engine)
        print(json.dumps(counts, separators=(",", ":")), file=sys.stderr)
    except OSError as error:
        print(f"stream_engine: I/O error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
