import importlib
import os
from pathlib import Path
import sys
import unittest

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))
sys.path.append(str(Path(__file__).resolve().parents[3] / "261208" / "tests"))
from oracle import GOLDEN, GOLDEN_DIAGNOSTICS, GOLDEN_ROWS, event, reference, watermark


class Grade(unittest.TestCase):
    def test_window_boundary(self):
        self.assertEqual(impl.run(GOLDEN), (GOLDEN_ROWS, GOLDEN_DIAGNOSTICS))

    def test_id_is_released_and_late_has_priority(self):
        records = [event("a", 11, -3), watermark(12), event("a", 9, 2),
                   watermark(22), event("a", 25, 7), event("a", 25, 8)]
        self.assertEqual(impl.run(records), reference(records, 10, 2, 10, 100))

    def test_capacity_and_custom_width(self):
        records = [event("a", 1, 2, "b"), event("b", 2, 3, "a"),
                   watermark(4), event("b", 6, 4, "a"), event("c", 7, 8, "a")]
        self.assertEqual(impl.run(records, 4, 0, 1, 1), reference(records, 4, 0, 1, 1))
        self.assertEqual(impl.run([]), reference([], 10, 2, 10, 100))
