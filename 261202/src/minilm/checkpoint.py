"""Atomic checkpoint storage and a bounded FIFO interface for GPU workers."""

from contextlib import contextmanager
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pickle
import re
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
MANIFEST = "generations.json"
MANIFEST_LIMIT = 512
GENERATION = re.compile(r"generation-([0-9a-f]{64})\.pt")
DIGEST = re.compile(r"[0-9a-f]{64}")


class CapacityError(OSError):
    """There is insufficient room to preserve the current checkpoint."""


class CheckpointStore:
    def __init__(self, root: Path, free_space=None) -> None:
        self.root = root
        self.free_space = free_space or (lambda path: shutil.disk_usage(path).free)

    @contextmanager
    def _lock(self, exclusive: bool):
        directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield directory
        finally:
            os.close(directory)

    def ensure_space(self, size: int) -> None:
        if not 0 < size <= MAX_CHECKPOINT:
            raise CapacityError("checkpoint size exceeds the registered limit")
        for path in (self.root, Path("/mnt/c")):
            if self.free_space(path) < FREE_FLOOR + size + 4096:
                raise CapacityError(f"checkpoint disk floor would be crossed: {path}")

    def _generation_path(self, digest: str) -> Path:
        return self.root / f"generation-{digest}.pt"

    def _generations(self) -> list[str] | None:
        try:
            with (self.root / MANIFEST).open("rb") as file:
                raw = file.read(MANIFEST_LIMIT + 1)
        except FileNotFoundError:
            return None
        if len(raw) > MANIFEST_LIMIT:
            raise ValueError("checkpoint manifest exceeds the size limit")
        generations = json.loads(raw)
        if (not isinstance(generations, list) or len(generations) > 2
                or any(not isinstance(item, str) or not DIGEST.fullmatch(item) for item in generations)
                or len(set(generations)) != len(generations)):
            raise ValueError("invalid checkpoint manifest")
        return generations

    @staticmethod
    def _read_payload(path: Path) -> bytes:
        with path.open("rb") as file:
            data = file.read(MAX_CHECKPOINT + 1)
        if not 0 < len(data) <= MAX_CHECKPOINT:
            raise ValueError("checkpoint size outside limit")
        return data

    def _read_generation(self, digest: str) -> bytes:
        data = self._read_payload(self._generation_path(digest))
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("checkpoint generation SHA-256 differs")
        return data

    def read(self, name: str = "last") -> bytes:
        if name not in ("last", "previous"):
            raise ValueError("invalid checkpoint name")
        with self._lock(exclusive=False):
            generations = self._generations()
            if generations is None:
                return self._read_payload(self.root / f"{name}.pt")
            index = ("last", "previous").index(name)
            if index >= len(generations):
                raise FileNotFoundError(errno.ENOENT, "no committed checkpoint", name)
            try:
                return self._read_generation(generations[index])
            except FileNotFoundError as error:
                raise ValueError(f"committed checkpoint file missing: {name}") from error

    @staticmethod
    def _write_synced(path: Path, payload: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())

    def _prune(self, generations: list[str] | None) -> None:
        for path in self.root.iterdir():
            match = GENERATION.fullmatch(path.name)
            if match and (generations is None or match[1] not in generations):
                path.unlink()
            elif path.name.startswith((".candidate-", ".interrupted-")) and path.is_dir():
                shutil.rmtree(path)
            elif generations is not None and path.name in ("last.pt", "previous.pt"):
                path.unlink()

    def _recover(self, directory: int) -> list[str] | None:
        generations = self._generations()
        if generations is not None:
            for digest in generations:
                if not 0 < self._generation_path(digest).stat().st_size <= MAX_CHECKPOINT:
                    raise ValueError("committed checkpoint size outside limit")
        # A prior writer may have been killed just after replacing the manifest.
        # Sync its selected pair before removing anything it no longer references.
        os.fsync(directory)
        self._prune(generations)
        return generations

    def _publish(self, temporary: Path, directory: int, generations: list[str]) -> None:
        self._write_synced(temporary, json.dumps(generations).encode() + b"\n")
        os.replace(temporary, self.root / MANIFEST)
        os.fsync(directory)

    def save(self, payload: bytes) -> str:
        expected = hashlib.sha256(payload).hexdigest()
        try:
            with self._lock(exclusive=True) as directory:
                self.ensure_space(len(payload))
                prior = self._recover(directory)
                legacy_last = self.root / "last.pt"
                if prior is None and legacy_last.exists():
                    current = hashlib.sha256(self._read_payload(legacy_last)).hexdigest()
                else:
                    current = prior[0] if prior else None
                if current == expected:
                    if prior is not None:
                        self._read_generation(expected)
                    return expected

                with tempfile.TemporaryDirectory(prefix=".candidate-", dir=self.root) as scratch:
                    staged = Path(scratch) / "checkpoint.pt"
                    self._write_synced(staged, payload)
                    candidate = self._read_payload(staged)
                    if hashlib.sha256(candidate).hexdigest() != expected:
                        raise OSError("invalid candidate checksum")
                    decode_checkpoint(candidate)

                    generation = self._generation_path(expected)
                    if generation.exists():
                        self._read_generation(expected)
                    else:
                        os.replace(staged, generation)
                    if prior is None and current is not None:
                        os.link(legacy_last, self._generation_path(current))
                    # Make the candidate name durable before publishing the manifest.
                    os.fsync(directory)
                    generations = [expected, current] if current is not None else [expected]
                    self._publish(Path(scratch) / MANIFEST, directory, generations)

                self._prune(generations)
                return expected
        except OSError as error:
            if error.errno in (errno.ENOSPC, errno.EDQUOT):
                raise CapacityError("capacity exhausted during checkpoint save") from error
            raise

    def discard_benchmark(self, expected: bytes) -> None:
        with self._lock(exclusive=True) as directory:
            generations = self._recover(directory)
            if generations is None:
                actual = hashlib.sha256(self._read_payload(self.root / "last.pt")).hexdigest()
            elif len(generations) == 1:
                actual = hashlib.sha256(self._read_generation(generations[0])).hexdigest()
            else:
                raise ValueError("expected one benchmark checkpoint")
            if actual.encode() != expected:
                raise ValueError("benchmark checkpoint digest differs")
            with tempfile.TemporaryDirectory(prefix=".candidate-", dir=self.root) as scratch:
                self._publish(Path(scratch) / MANIFEST, directory, [])
            self._prune([])

    def interrupted_save(self, payload: bytes) -> str:
        """Failure injection: kill a writer after half of a candidate is durable."""
        self.ensure_space(len(payload))
        original = self.read()
        with self._lock(exclusive=True) as directory:
            self._recover(directory)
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
        store.discard_benchmark(payload)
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
