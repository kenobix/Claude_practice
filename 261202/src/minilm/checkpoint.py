"""Atomic checkpoint storage and a bounded FIFO interface for GPU workers."""

import errno
import hashlib
import json
import os
from pathlib import Path
import pickle
import shutil
import signal
import stat
import subprocess
import sys
import tempfile

from minilm.train import decode_checkpoint


MAX_CHECKPOINT = 80 * 1024**2
FREE_FLOOR = 50 * 1024**3
VOLUMES = ("benchmark", "resume")


class CapacityError(OSError):
    """There is insufficient room to preserve the current checkpoint."""


class CheckpointStore:
    def __init__(self, root: Path, free_space=None) -> None:
        self.root = root
        self.free_space = free_space or (lambda path: shutil.disk_usage(path).free)

    def ensure_space(self, size: int) -> None:
        if not 0 < size <= MAX_CHECKPOINT:
            raise CapacityError("checkpoint size exceeds the registered limit")
        for path in (self.root, Path("/mnt/c")):
            if self.free_space(path) < FREE_FLOOR + size:
                raise CapacityError(f"checkpoint disk floor would be crossed: {path}")

    def read(self, name: str = "last") -> bytes:
        if name not in ("last", "previous"):
            raise ValueError("invalid checkpoint name")
        with (self.root / f"{name}.pt").open("rb") as file:
            data = file.read(MAX_CHECKPOINT + 1)
        if not 0 < len(data) <= MAX_CHECKPOINT:
            raise ValueError("checkpoint size outside limit")
        return data

    def save(self, payload: bytes) -> str:
        self.ensure_space(len(payload))
        expected = hashlib.sha256(payload).hexdigest()
        last = self.root / "last.pt"
        try:
            with tempfile.TemporaryDirectory(prefix=".candidate-", dir=self.root) as scratch:
                staged = Path(scratch) / "checkpoint.pt"
                with staged.open("xb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                candidate = staged.read_bytes()
                if hashlib.sha256(candidate).hexdigest() != expected:
                    raise OSError("invalid candidate checksum")
                decode_checkpoint(candidate)
                if last.exists():
                    retained = Path(scratch) / "previous.pt"
                    os.link(last, retained)
                    os.replace(retained, self.root / "previous.pt")
                os.replace(staged, last)
                directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        except OSError as error:
            if error.errno in (errno.ENOSPC, errno.EDQUOT):
                raise CapacityError("capacity exhausted during checkpoint save") from error
            raise
        return expected

    def interrupted_save(self, payload: bytes) -> str:
        """Failure injection: kill a writer after half of a candidate is durable."""
        self.ensure_space(len(payload))
        original = self.read()
        with tempfile.TemporaryDirectory(prefix=".interrupted-", dir=self.root) as scratch:
            staged = Path(scratch) / "checkpoint.pt"
            child = subprocess.run(
                [sys.executable, "-B", "-c",
                 "import os, signal, sys\n"
                 "with open(sys.argv[1], 'xb') as out:\n"
                 "    out.write(sys.stdin.buffer.read())\n"
                 "    out.flush()\n"
                 "    os.fsync(out.fileno())\n"
                 "os.kill(os.getpid(), signal.SIGKILL)\n",
                 str(staged)],
                input=payload[:len(payload) // 2], timeout=20, check=False,
            )
            if child.returncode != -signal.SIGKILL or staged.stat().st_size != len(payload) // 2:
                raise RuntimeError("write interruption was not injected")
            if self.read() != original:
                raise RuntimeError("interrupted save changed the previous good checkpoint")
        return hashlib.sha256(original).hexdigest()


def exchange(endpoint: Path, volume: str, operation: str, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_CHECKPOINT:
        raise CapacityError("checkpoint size exceeds the registered limit")
    with (endpoint / "request.fifo").open("wb") as stream:
        stream.write(json.dumps([volume, operation, len(payload)]).encode() + b"\n")
        stream.write(payload)
    with (endpoint / "response.fifo").open("rb") as stream:
        status = stream.readline(4096).decode().strip()
        body = stream.read(MAX_CHECKPOINT + 1)
    if status == "capacity":
        raise CapacityError(body.decode())
    if status != "ok" or len(body) > MAX_CHECKPOINT:
        raise RuntimeError(f"checkpoint writer failed: {status} {body.decode(errors='replace')}")
    return body


def handle(endpoint: Path) -> bytes:
    with (endpoint / "request.fifo").open("rb") as stream:
        volume, operation, size = json.loads(stream.readline(4096))
        if volume not in VOLUMES or type(size) is not int or not 0 <= size <= MAX_CHECKPOINT:
            raise ValueError("request outside registered scope")
        payload = stream.read(size)
        if len(payload) != size or stream.read(1):
            raise ValueError("incomplete or oversized request")

    store = CheckpointStore(endpoint / volume)
    if operation in ("last", "previous") and not payload:
        return store.read(operation)
    if operation == "save" and payload:
        return store.save(payload).encode()
    if operation == "discard" and volume == "benchmark":
        if hashlib.sha256(store.read()).hexdigest().encode() != payload:
            raise ValueError("benchmark checkpoint digest differs")
        (store.root / "last.pt").unlink()
        return b""
    if operation == "interrupt" and volume == "resume" and payload:
        return store.interrupted_save(payload).encode()
    if operation == "low-space" and volume == "resume" and payload:
        # Exercise the same capacity calculation without filling the disk.
        return CheckpointStore(store.root, free_space=lambda _: FREE_FLOOR).save(payload).encode()
    raise ValueError("invalid checkpoint operation")


def serve(endpoint: Path) -> None:
    if not endpoint.is_absolute() or stat.S_IMODE(endpoint.stat().st_mode) != 0o700:
        raise ValueError("checkpoint service requires a private absolute directory")
    for volume in VOLUMES:
        (endpoint / volume).mkdir(mode=0o700)
    for name in ("request.fifo", "response.fifo"):
        os.mkfifo(endpoint / name, 0o600)
    print("MINILM_CHECKPOINT_READY", flush=True)
    while True:
        try:
            body = b"ok\n" + handle(endpoint)
        except CapacityError as error:
            body = b"capacity\n" + str(error).encode()
        except (OSError, ValueError, RuntimeError, EOFError, pickle.UnpicklingError) as error:
            body = b"error\n" + str(error).encode()
        with (endpoint / "response.fifo").open("wb") as stream:
            stream.write(body)


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
