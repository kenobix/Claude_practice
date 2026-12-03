"""Run under the standard sandbox. All persistent GPU-run writes happen here."""
import hashlib
import json
import os
from pathlib import Path
import sys


NAMES = {"last", "previous", "reference", "draft"}
LIMIT = 32 * 1024 * 1024


def exchange(endpoint, operation, name="", payload=b""):
    root = Path(endpoint)
    with (root / "request.fifo").open("wb") as stream:
        stream.write(json.dumps([operation, name, len(payload)]).encode() + b"\n")
        stream.write(payload)
    with (root / "response.fifo").open("rb") as stream:
        status = stream.readline()
        if status != b"ok\n":
            raise RuntimeError(f"checkpoint store: {status.decode().strip()}")
        return stream.read(LIMIT + 1)


def save(path, payload):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def handle(root, log):
    with (root / "request.fifo").open("rb") as stream:
        operation, name, size = json.loads(stream.readline(4096))
        if not 0 <= size <= LIMIT:
            raise ValueError("size limit")
        data = stream.read(size)
        if len(data) != size or stream.read(1):
            raise ValueError("invalid payload size")
    if operation == "event" and not name:
        event = json.loads(data)
        log.write(json.dumps(event, sort_keys=True) + "\n")
        log.flush()
        return b""
    if name not in NAMES:
        raise ValueError("unknown checkpoint name")
    path = root / f"{name}.pt"
    if operation == "read" and not data:
        return path.read_bytes()
    if operation == "save" and name in {"draft", "reference"} and data:
        save(path, data)
        return hashlib.sha256(data).hexdigest().encode()
    if operation == "discard" and name == "draft" and data:
        if hashlib.sha256(path.read_bytes()).hexdigest().encode() != data:
            raise ValueError("draft hash mismatch")
        path.unlink()
        return b""
    if operation == "publish" and name == "draft" and not data:
        last, previous = root / "last.pt", root / "previous.pt"
        if last.exists():
            replacement = root / "previous.next"
            os.link(last, replacement)
            os.replace(replacement, previous)
        os.replace(path, last)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return b""
    raise ValueError("unknown operation")


def serve(root):
    assert root.is_absolute() and root.stat().st_mode & 0o077 == 0
    with (root / "events.jsonl").open("x", encoding="utf-8") as log:
        os.mkfifo(root / "request.fifo", 0o600)
        os.mkfifo(root / "response.fifo", 0o600)
        print("G3_CHECKPOINT_STORE_READY", flush=True)
        while True:
            try:
                response = b"ok\n" + handle(root, log)
            except (OSError, ValueError) as error:
                response = f"error: {error}\n".encode()
            with (root / "response.fifo").open("wb") as stream:
                stream.write(response)


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
