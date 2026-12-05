"""Run a Python evaluator input in a read-only, time-bounded WSL2 worker."""

from dataclasses import dataclass
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile


BOOTSTRAP = """
import os, resource, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from probe_isolation import restrict, restrict_syscalls
stage, entry, cpu, memory, output = sys.argv[2:7]
for resource_id, limit in ((resource.RLIMIT_CPU, cpu), (resource.RLIMIT_AS, memory),
                           (resource.RLIMIT_FSIZE, output)):
    bound = int(limit)
    resource.setrlimit(resource_id, (bound, bound))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
python = Path(sys.executable).resolve(strict=True)
restrict(Path(stage), python)
restrict_syscalls()
worker = ("import runpy, sys; stage, entry = sys.argv[1:3]; "
          "sys.argv = sys.argv[2:]; sys.path.insert(0, stage); runpy.run_path(entry, run_name='__main__')")
os.execve(python, [str(python), "-I", "-S", "-B", "-c", worker, stage, entry, *sys.argv[7:]], os.environ)
"""


@dataclass(frozen=True)
class WorkerResult:
    exit_code: int | None
    timed_out: bool
    output_at_limit: bool
    stdout: bytes
    stderr: bytes
    unreaped_pid: int | None


class WorkerCleanupError(RuntimeError):
    def __init__(self, pid):
        self.unreaped_pid = pid
        super().__init__(f"Worker termination unconfirmed (PID {pid})")


def stop_worker(worker):
    try:
        os.killpg(worker.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        return worker.wait(timeout=1)
    except subprocess.TimeoutExpired:
        # The evaluator must invalidate the run and retain the unreaped PID.
        return None


def run_worker(stage, entry, *, timeout_seconds, memory_bytes, output_bytes, args=()):
    """Launch from an immutable stage and mutability boundary fixed by the evaluator."""
    if sys.platform != "linux":
        raise ValueError("The worker requires the Linux isolation path")
    stage = Path(stage)
    metadata = stage.lstat()
    if (not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o700):
        raise ValueError("Worker input requires a private, owned directory")
    stage = stage.resolve(strict=True)
    entry = (stage / entry).resolve(strict=True)
    if not stage.is_dir() or not entry.is_relative_to(stage) or not entry.is_file() or entry.suffix != ".py":
        raise ValueError("Python worker entry must be inside its staged input")
    if (type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0
            or type(memory_bytes) is not int or memory_bytes <= 0
            or type(output_bytes) is not int or output_bytes <= 0):
        raise ValueError("Explicit positive worker limits required")
    launcher = str(Path(__file__).resolve().parent)
    interpreter = str(Path(sys.executable).resolve(strict=True))
    command = [interpreter, "-I", "-S", "-B", "-c", BOOTSTRAP, launcher,
               str(stage), str(entry), str(math.ceil(timeout_seconds)), str(memory_bytes),
               str(output_bytes), *args]
    environment = {"LANG": "C", "PATH": "/usr/bin"}
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        worker = subprocess.Popen(command, cwd=stage, env=environment, stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=err, close_fds=True, start_new_session=True)
        timed_out = False
        try:
            exit_code = worker.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            exit_code = stop_worker(worker)
        except BaseException as error:
            if stop_worker(worker) is None:
                raise WorkerCleanupError(worker.pid) from error
            raise
        out.seek(0)
        err.seek(0)
        output_at_limit = any(os.fstat(stream.fileno()).st_size >= output_bytes for stream in (out, err))
        return WorkerResult(exit_code, timed_out, output_at_limit, out.read(output_bytes),
                            err.read(output_bytes), worker.pid if exit_code is None else None)
