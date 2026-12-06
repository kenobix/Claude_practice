import importlib
import os
from struct import pack, unpack
import unittest


impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_fanout_late_reader(self):
        steps = [("h", "x"), ("a", "h"), ("e", "a"), ("l", "h")]
        self.assertEqual(impl.release_schedule(steps, ["e", "l"]), ("x", None, "a", "h"))

    def test_result_used_as_input_remains_pinned(self):
        steps = [("h", "x"), ("a", "h"), ("o", "a")]
        self.assertEqual(impl.release_schedule(steps, ["x", "h", "o"]), (None, None, "a"))
        self.assertEqual(impl.release_schedule([], ["x"]), ())

    def test_channel_zero_and_even_rounding(self):
        self.assertEqual(impl.encode_channel([0., 0.]), ((0, 0), 1.))
        self.assertEqual(impl.encode_channel([127., -127., 0.5, 1.5, 2.5, -1.5]),
                         ((127, -127, 0, 2, 2, -2), 1.))

    def test_float32_scale_floor_and_non_integer_scale(self):
        tiny = 2.**-149
        self.assertEqual(impl.encode_channel([tiny, -tiny]), ((1, -1), tiny))
        codes, scale = impl.encode_channel([1., 0.5, -0.25])
        self.assertEqual((codes, scale), ((127, 64, -32), unpack("<f", pack("<f", 1 / 127))[0]))
