import io
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from oracle import GOLDEN, GOLDEN_DIAGNOSTICS, GOLDEN_ROWS, encode, event, reference, result, watermark
from stream_engine.__main__ import MAX_LINE, MAX_TIME, run
from stream_engine.engine import Engine, Event

ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-B", "-m", "stream_engine", "--width", "10", "--lateness", "2"]


def process(records, width=10, late=2, windows=4096, ids=65536):
    data = records if isinstance(records, bytes) else encode(records)
    out = io.StringIO()
    counts = run(io.BytesIO(data), out, Engine(width, late, windows, ids))
    return [json.loads(line) for line in out.getvalue().splitlines()], counts


class StreamTests(unittest.TestCase):
    def test_hand_calculated_fixture(self):
        self.assertEqual(process(GOLDEN), (GOLDEN_ROWS, GOLDEN_DIAGNOSTICS))

    def test_finalization_boundary_and_order(self):
        rows, counts = process([event("a", 9, 2, "z"), event("b", 8, 8, "a"), watermark(11),
                                event("c", 1, 1, "z"), event("d", 10, 3), watermark(12),
                                event("e", 8, 9, "a"), watermark(12)])
        self.assertEqual(rows, [result(10, "a", 1, 8), result(10, "z", 2, 3), result(20, "x", 1, 3)])
        self.assertEqual((counts["late"], counts["watermark"]), (1, 3))

    def test_cross_window_conflict_and_reuse(self):
        rows, counts = process([event("a", 0, 1), event("a", 14, 99, "z"), event("a", 0, 1),
                                watermark(12), event("a", 0, 1), event("a", 14, 8, "z")])
        self.assertEqual(rows, [result(10, "x", 1, 1), result(20, "z", 1, 8)])
        self.assertEqual((counts["conflict"], counts["duplicate"], counts["late"]), (1, 1, 1))

    def test_capacity_rejection_does_not_reserve_ids_or_modify_rows(self):
        core = Engine(10, 2, 1, 2)
        self.assertEqual(core.submit(Event("a", "x", 9, 5)), "accepted")
        self.assertEqual(core.submit(Event("b", "z", 20, 90)), "capacity")
        self.assertEqual(core.submit(Event("c", "x", 3, 7)), "accepted")
        self.assertEqual(core.submit(Event("d", "x", 1, 90)), "capacity")
        self.assertEqual(core.submit(Event("a", "x", 9, 5)), "duplicate")
        self.assertEqual(core.advance(12), [result(10, "x", 2, 12)])
        self.assertEqual(core.submit(Event("b", "z", 20, 90)), "accepted")
        self.assertEqual(core.submit(Event("d", "z", 20, 8)), "accepted")
        self.assertEqual(core.finish(), [result(30, "z", 2, 98)])
        self.assertEqual(core.finish(), [])
        with self.assertRaises(RuntimeError):
            core.advance(99)

    def test_fixed_seed_reference(self):
        for seed in (0, 7, 42):
            rng = random.Random(seed)
            records = []
            for tick in range(0, 80, 5):
                records.extend(event(str(rng.randrange(25)), max(0, tick + rng.randrange(-15, 21)),
                                     rng.randrange(-9, 10), str(rng.randrange(4))) for _ in range(23))
                records.extend((records[-1], watermark(tick), watermark(max(0, tick - 1))))
            with self.subTest(seed=seed):
                self.assertEqual(process(records, 7, 4, 9, 13), reference(records, 7, 4, 9, 13))

    def test_oversize_line_recovers_and_accepts_exact_limit(self):
        normal = encode([event("a", 9, 7)]).rstrip(b"\n")
        limit = normal + b" " * (MAX_LINE - len(normal))
        data = limit + b"\n" + limit + b" \n" + b"x" * (MAX_LINE * 9) + b"\n"
        data += encode([event("b", 2, 4)]).rstrip(b"\n")

        class BoundedInput(io.BytesIO):
            def readline(self, size=-1):
                if not 0 < size <= MAX_LINE + 2:
                    raise AssertionError("unbounded read")
                return super().readline(size)

        out = io.StringIO()
        counts = run(BoundedInput(data), out, Engine(10, 2, 3, 3))
        self.assertEqual(json.loads(out.getvalue()), result(10, "x", 2, 11))
        self.assertEqual(counts["invalid"], 2)

    def test_invalid_rows_and_utf8_sizes(self):
        invalid = [b"", b"[]", b"\xff", b"{", b'{"kind":"watermark","time":3,"time":2}',
                   b'{"kind":"watermark","time":NaN}', b'{"kind":"watermark","time":true}',
                   b'{"kind":"watermark","time":4,"other":0}', b'{"kind":"event"}']
        extra = [event("a", True, 0), event("a", -1, 0), event("a", MAX_TIME + 1, 0),
                 event("a", 3, False), event("a", 3, -MAX_TIME - 2), event("", 3, 4),
                 event("a", 3, 4, "é" * 65), event("a", 3, 4, "\ud800")]
        data = b"\n".join(invalid) + b"\n" + encode(extra + [event("a", 3, 4, "é" * 64)])
        found, counts = process(data)
        self.assertEqual(found, [result(10, "é" * 64, 1, 4)])
        self.assertEqual((counts["invalid"], counts["accepted"]), (len(extra) + len(invalid), 1))

    def test_exact_sum_and_wide_window_end(self):
        rows, counts = process([event("a", MAX_TIME, MAX_TIME), event("b", MAX_TIME, MAX_TIME),
                                watermark(MAX_TIME)], width=MAX_TIME)
        self.assertEqual(rows, [result(2 * MAX_TIME, "x", 2, 2 * MAX_TIME, MAX_TIME)])
        self.assertEqual(counts["accepted"], 2)

    def test_window_output_is_flushed_before_reading_next_input(self):
        output = io.StringIO()

        def feed():
            yield encode([event("a", 0, 5)])
            yield encode([watermark(12)])
            self.assertTrue(writer.flushed, "the boundary must publish before reading again")
            self.assertEqual(json.loads(output.getvalue()), result(10, "x", 1, 5))

        class Input:
            def __init__(self):
                self.lines = iter(feed())

            def readline(self, size):
                return next(self.lines, b"")

        class Output:
            flushed = False

            def write(self, data):
                output.write(data)

            def flush(self):
                self.flushed = True

        writer = Output()
        run(Input(), writer, Engine(10, 2, 3, 3))

    def test_cli_stdin_file_and_io_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.jsonl"
            path.write_bytes(encode(GOLDEN))
            for args in ([], [str(path)]):
                proc = subprocess.run(COMMAND + args, input=encode(GOLDEN), capture_output=True,
                                      cwd=ROOT, check=True, timeout=5)
                self.assertEqual([json.loads(line) for line in proc.stdout.splitlines()], GOLDEN_ROWS)
                self.assertEqual(json.loads(proc.stderr), GOLDEN_DIAGNOSTICS)
            missing = subprocess.run(COMMAND + [str(path) + ".absent"], capture_output=True, cwd=ROOT, timeout=5)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn(b"I/O error", missing.stderr)
        with open("/dev/full", "wb") as full:
            failed = subprocess.run(COMMAND, input=encode(GOLDEN), stdout=full,
                                    stderr=subprocess.PIPE, cwd=ROOT, timeout=5)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(b"I/O error", failed.stderr)
