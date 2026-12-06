from kata import COUNTERS, result


def run(records, width=10, lateness=2, max_windows=10, max_ids=100):
    windows = {}
    active = {}
    rows = []
    counters = dict.fromkeys(COUNTERS, 0)
    current = -1

    def flush(watermark):
        closing = [key for key in windows if watermark is None or key[0] + lateness <= watermark]
        for end, key in sorted(closing):
            total, ids = windows.pop((end, key))
            rows.append(result(end, key, len(ids), total, width))
            for event_id in ids:
                del active[event_id]

    for row in records:
        if row["kind"] == "watermark":
            if row["time"] < current:
                counters["watermark_regression"] += 1
            else:
                current = row["time"]
                counters["watermark"] += 1
                flush(current)
            continue

        end = (row["event_time"] // width + 1) * width
        group, event_id = (end, row["key"]), row["event_id"]
        if end + lateness <= current:
            counters["late"] += 1
        elif event_id in active:
            name = "duplicate" if active[event_id] == row else "conflict"
            counters[name] += 1
        elif len(active) == max_ids or (group not in windows and len(windows) == max_windows):
            counters["capacity"] += 1
        else:
            active[event_id] = row
            total, ids = windows.get(group, (0, []))
            ids.append(event_id)
            windows[group] = total + row["value"], ids
            counters["accepted"] += 1

    flush(None)
    return rows, counters
