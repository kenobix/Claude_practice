import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

import pytest


LAUNCHER = Path(__file__).resolve().parents[1] / "tools/l2_pilot_gpu.sh"


@pytest.fixture
def cpu_launcher():
    source = LAUNCHER.read_text()
    assert source.count("/usr/bin/timeout --kill-after=10s 170s") == 1
    source = source.replace("/usr/bin/timeout --kill-after=10s 170s",
                            "/usr/bin/timeout --kill-after=0.25s 0.9s")
    start = source.index("    exec /usr/bin/env CUDA_VISIBLE_DEVICES")
    end = source.index("\n  ' minilm-pilot", start)
    source = source[:start] + '    exec "$venv/bin/python" -I -S -B "$endpoint/worker.py" "$slot_start"' + source[end:]
    with tempfile.TemporaryDirectory(prefix="claude-practice-261202-l2-pilot-test-", dir="/tmp") as directory:
        endpoint = Path(directory)
        (endpoint / "launcher.sh").write_text(source)
        os.mkfifo(endpoint / "run.fifo", 0o600)
        yield endpoint


def test_fifo_without_reader_is_under_outer_timeout(cpu_launcher):
    (cpu_launcher / "worker.py").write_text("raise AssertionError('worker must not launch')")
    result = subprocess.run(
        ["/bin/bash", str(cpu_launcher / "launcher.sh"), str(cpu_launcher)],
        capture_output=True, text=True, timeout=5, check=False,
    )
    assert result.returncode == 124 and "MINILM_GPU_EXIT 124" in result.stdout
    assert "worker must not launch" not in result.stderr


@pytest.mark.parametrize("hard_kill", [False, True])
def test_timeout_covers_worker_and_child_processes(cpu_launcher, hard_kill):
    worker = cpu_launcher / "worker.py"
    worker.write_text(
        "import os, signal, subprocess, sys, time\n"
        "print('slot_start', sys.argv[1], flush=True)\n"
        "def finish(signum, frame):\n"
        "    time.sleep(0.04)\n"
        "    print('cooperative_final_save', flush=True)\n"
        "    sys.exit(0)\n"
        + ("signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
           "child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c',\n"
           "   'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(15)'])\n"
           "print('child_pid', child.pid, flush=True)\n" if hard_kill
           else "signal.signal(signal.SIGTERM, finish)\n")
        + "time.sleep(15)\n"
    )
    command = ["/bin/bash", str(cpu_launcher / "launcher.sh"), str(cpu_launcher)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
        assert process.stdout.readline().startswith("MINILM_GPU_START ")
        time.sleep(0.20)
        collector_time = time.monotonic()
        with (cpu_launcher / "run.fifo").open("r+b", buffering=0) as fifo:
            stdout, stderr = process.communicate(timeout=5)
            os.set_blocking(fifo.fileno(), False)
            output = fifo.read(4096).decode()
    assert process.returncode == (128 + signal.SIGKILL if hard_kill else 124), (stdout, stderr, output)
    marker, slot_start = output.splitlines()[0].split()
    assert marker == "slot_start"
    assert float(slot_start) < collector_time
    if hard_kill:
        marker, pid = output.splitlines()[1].split()
        assert marker == "child_pid"
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            state = "gone"
        assert state in ("Z", "gone")
    else:
        assert "cooperative_final_save" in output
