import importlib
import os
import unittest

from kata import Recovery, encode

impl = importlib.import_module(os.environ.get("KATA_IMPL", "kata"))


class Grade(unittest.TestCase):
    def test_put_update_delete_and_offsets(self):
        frames = [encode(1, "put", "a", "one"), encode(2, "put", "a", "two"),
                  encode(3, "put", "b", ""), encode(4, "delete", "a")]
        log = b"".join(frames)
        self.assertEqual(impl.recover(log), Recovery({"b": ""}, 4, len(log), False))
        self.assertEqual(impl.recover(b""), Recovery({}, 0, 0, False))

    def test_partial_final_frame_recovers_only_prefix(self):
        first, second = encode(1, "put", "a", "ok"), encode(2, "delete", "a")
        for length in range(1, len(second)):
            with self.subTest(length=length):
                self.assertEqual(impl.recover(first + second[:length]),
                                 Recovery({"a": "ok"}, 1, len(first), True))

    def test_complete_crc_failure_is_not_an_incomplete_tail(self):
        valid = encode(1, "put", "a", "old")
        tampered = valid.replace(b"old", b"new")
        with self.assertRaises(ValueError):
            impl.recover(tampered)
        bad_header = bytes([valid[0] ^ 1]) + valid[1:8]
        with self.assertRaises(ValueError):
            impl.recover(bad_header)

    def test_rejects_gap_invalid_operation_and_oversize_header(self):
        for frame in [encode(2, "put", "a", "x"), encode(1, "ignore", "a"),
                      encode(1, "put", "", "x"), encode(1, "put", "a", "x" * 257)]:
            with self.assertRaises(ValueError):
                impl.recover(frame)
