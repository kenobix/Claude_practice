"""State for a single event stream."""
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    key: str
    timestamp: int
    value: int


@dataclass(slots=True)
class Bucket:
    total: int = 0
    event_ids: list[str] = field(default_factory=list)


class Engine:
    def __init__(self, width: int, lateness: int, max_windows: int, max_ids: int):
        self.width = width
        self.lateness = lateness
        self.max_windows = max_windows
        self.max_ids = max_ids
        self.watermark = -1  # Valid event times and watermarks are nonnegative.
        self.closed = False
        self.buckets: dict[tuple[int, str], Bucket] = {}
        self.events: dict[str, Event] = {}

    def submit(self, event: Event) -> str:
        self._ensure_open()
        end = (event.timestamp // self.width + 1) * self.width
        if end + self.lateness <= self.watermark:
            return "late"
        previous = self.events.get(event.event_id)
        if previous is not None:
            return "duplicate" if previous == event else "conflict"
        key = (end, event.key)
        bucket = self.buckets.get(key)
        if len(self.events) >= self.max_ids or (bucket is None and len(self.buckets) >= self.max_windows):
            return "capacity"
        if bucket is None:
            bucket = self.buckets[key] = Bucket()
        self.events[event.event_id] = event
        bucket.event_ids.append(event.event_id)
        bucket.total += event.value
        return "accepted"

    def advance(self, timestamp: int) -> list[dict] | None:
        self._ensure_open()
        if timestamp < self.watermark:
            return None
        if timestamp == self.watermark:
            return []
        self.watermark = timestamp
        return self._finalize(timestamp - self.lateness)

    def finish(self) -> list[dict]:
        if self.closed:
            return []
        self.closed = True
        return self._finalize(None)

    def _ensure_open(self) -> None:
        if self.closed:
            raise RuntimeError("stream is closed")

    def _finalize(self, through: int | None) -> list[dict]:
        ready = sorted(key for key in self.buckets if through is None or key[0] <= through)
        rows = []
        for end, key in ready:
            bucket = self.buckets.pop((end, key))
            for event_id in bucket.event_ids:
                del self.events[event_id]
            rows.append({"window_start": end - self.width, "window_end": end, "key": key,
                         "count": len(bucket.event_ids), "sum": bucket.total})
        return rows
