"""Exercise format. All integers in the frame use little-endian byte order."""
from dataclasses import dataclass
import json
import struct
from zlib import crc32

U32 = struct.Struct("<I")
HEADER_SIZE = 2 * U32.size
MAX_BODY = 256


@dataclass(frozen=True)
class Recovery:
    values: dict
    sequence: int
    valid_bytes: int
    incomplete_tail: bool


def encode(sequence, operation, key, value=None):
    """Create synthetic records for the exercise."""
    body = json.dumps([sequence, operation, key, value], separators=(",", ":")).encode("utf-8")
    length = U32.pack(len(body))
    header = length + U32.pack(crc32(length))
    return header + body + U32.pack(crc32(header + body))


def recover(log):
    """Replay the validated prefix. Raise ValueError on complete corrupt records."""
    raise NotImplementedError("TODO: validate frame and CRCs, replay sequence and track offset")
