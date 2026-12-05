"""Hand-checked example and a small list-based reference for tests."""
import json

EVENT = "event"
WATERMARK = "watermark"


def event(event_id, tick, value, key="x"):
    return {"kind": EVENT, "event_id": event_id, "key": key, "event_time": tick, "value": value}


def watermark(tick):
    return {"kind": WATERMARK, "time": tick}


def result(end, key, count, total, width=10):
    return {"window_start": end - width, "window_end": end, "key": key, "count": count, "sum": total}


def encode(records):
    return b"".join((json.dumps(record) + "\n").encode() for record in records)


GOLDEN = [
    event("a", 9, 5), event("b", 2, 7), event("a", 9, 5), event("c", 10, 3),
    watermark(11), watermark(11), watermark(12), watermark(11), event("z", 9, 8),
]
GOLDEN_ROWS = [result(10, "x", 2, 12), result(20, "x", 1, 3)]
GOLDEN_DIAGNOSTICS = {
    "accepted": 3, "duplicate": 1, "conflict": 0, "late": 1, "capacity": 0,
    "invalid": 0, "watermark": 3, "watermark_regression": 1,
}


def reference(records, width, lateness, max_windows, max_ids):
    active = []
    current = -1
    rows = []
    counts = dict.fromkeys(GOLDEN_DIAGNOSTICS, 0)

    def end(tick):
        return tick - (tick % width) + width

    def flush(deadline):
        groups = {}
        remaining = []
        for row in active:
            closing = end(row["event_time"])
            if deadline is not None and closing + lateness > deadline:
                remaining.append(row)
                continue
            groups.setdefault((closing, row["key"]), []).append(row["value"])
        rows.extend(result(closing, key, len(values), sum(values), width)
                    for (closing, key), values in sorted(groups.items()))
        return remaining

    for row in records:
        if row["kind"] == WATERMARK:
            if row["time"] < current:
                counts["watermark_regression"] += 1
            else:
                counts["watermark"] += 1
                current = row["time"]
                active = flush(current)
            continue
        closing = end(row["event_time"])
        if closing + lateness <= current:
            counts["late"] += 1
            continue
        existing = next((old for old in active if old["event_id"] == row["event_id"]), None)
        if existing is not None:
            counts["duplicate" if existing == row else "conflict"] += 1
            continue
        keys = {(end(x["event_time"]), x["key"]) for x in active}
        if len(active) == max_ids or ((closing, row["key"]) not in keys and len(keys) == max_windows):
            counts["capacity"] += 1
        else:
            active.append(row)
            counts["accepted"] += 1
    flush(None)
    return rows, counts
