import json
from zlib import crc32

from kata import HEADER_SIZE, MAX_BODY, Recovery, U32


def recover(log):
    values = {}
    sequence = offset = 0
    while offset < len(log):
        if len(log) - offset < HEADER_SIZE:
            break
        header = log[offset:offset + HEADER_SIZE]
        length = U32.unpack_from(header)[0]
        header_crc = U32.unpack_from(header, U32.size)[0]
        if header_crc != crc32(header[:U32.size]) or not 0 < length <= MAX_BODY:
            raise ValueError("invalid frame header")
        body_end = offset + HEADER_SIZE + length
        end = body_end + U32.size
        if end > len(log):
            break
        checksum = U32.unpack_from(log, body_end)[0]
        if checksum != crc32(log[offset:body_end]):
            raise ValueError("invalid frame CRC")
        record = json.loads(log[offset + HEADER_SIZE:body_end].decode("utf-8"))
        if not isinstance(record, list) or len(record) != 4:
            raise ValueError("invalid record")
        number, operation, key, value = record
        if type(number) is not int or number != sequence + 1 or not isinstance(key, str) or not key:
            raise ValueError("invalid sequence or key")
        if operation == "put" and isinstance(value, str):
            values[key] = value
        elif operation == "delete" and value is None:
            values.pop(key, None)
        else:
            raise ValueError("invalid operation")
        sequence = number
        offset = end
    return Recovery(values, sequence, offset, offset < len(log))
