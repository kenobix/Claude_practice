"""A bounded input stream of prevalidated events and watermarks."""
COUNTERS = ("accepted", "duplicate", "conflict", "late", "capacity", "invalid",
            "watermark", "watermark_regression")


def result(end, key, count, total, width):
    return {"window_start": end - width, "window_end": end, "key": key,
            "count": count, "sum": total}


def run(records, width=10, lateness=2, max_windows=10, max_ids=100):
    """Return (window_rows, counters). Flush remaining windows at EOF."""
    raise NotImplementedError("TODO: event windows, watermarks and duplicate detection")
