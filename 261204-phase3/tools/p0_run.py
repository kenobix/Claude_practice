"""Bounded supervisor for the one-shot MiniLM GPU profiling session."""

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

MIB = 1024**2
GIB_KIB = 1024**2
OUTPUT_LIMIT = 64 * MIB
FILE_LIMIT = 8 * MIB
TRACE_LIMIT = 7 * MIB
SUMMARY_LIMIT = MIB
INTERVAL = 2.0
GPU_NAME = "NVIDIA GeForce RTX 5070 Ti"
NVIDIA_SMI = "/usr/lib/wsl/lib/nvidia-smi"


class Stop(RuntimeError):
    """The current run cannot proceed safely."""


@dataclass(frozen=True)
class Gpu:
    uuid: str
    driver: str
    total_mib: int
    used_mib: int
    temperature_c: int
    power_w: float | None
    power_limit_w: float | None
    compute_pids: frozenset[int]


def number(text, unit):
    match = re.fullmatch(r"(\d+(?:\.\d+)?) " + unit, (text or "").strip())
    if match is None:
        raise Stop(f"GPU measurement unavailable ({unit})")
    value = float(match.group(1))
    if not math.isfinite(value):
        raise Stop(f"GPU measurement is not finite ({unit})")
    return value


def optional_watts(gpu, *paths):
    for path in paths:
        value = gpu.findtext(path, "").strip()
        if value not in ("", "N/A", "[N/A]", "[Not Supported]"):
            return number(value, "W")
    return None


def read_gpu():
    results = subprocess.run(
        [NVIDIA_SMI, "-q", "-x", "-i", "0"],
        capture_output=True, text=True, timeout=1, check=True,
    )
    return parse_gpu(results.stdout)


def parse_gpu(xml):
    root = ET.fromstring(xml)
    devices = root.findall("gpu")
    if root.tag != "nvidia_smi_log" or len(devices) != 1:
        raise Stop("expected one GPU in the NVIDIA SMI report")
    gpu = devices[0]
    uuid = gpu.findtext("uuid", "")
    driver = root.findtext("driver_version", "")
    if (gpu.findtext("product_name") != GPU_NAME
            or not re.fullmatch(r"GPU-[0-9a-fA-F-]+", uuid)
            or not re.fullmatch(r"[\d.]+", driver)):
        raise Stop("GPU identity is unavailable or differs from the approved device")
    processes = gpu.find("processes")
    if processes is None:
        raise Stop("GPU process inventory unavailable")
    inventory = (processes.text or "").strip()
    if (len(processes) == 0 and inventory != "None") or (len(processes) and inventory):
        raise Stop("GPU process inventory unavailable")
    compute_pids = set()
    for row in processes:
        kind = row.findtext("type", "")
        pid = row.findtext("pid", "")
        if row.tag != "process_info" or not pid.isdecimal() or int(pid) <= 0 or kind not in ("C", "G", "C+G", "M", "M+C", "O"):
            raise Stop("unrecognized GPU process inventory")
        if kind != "G":
            compute_pids.add(int(pid))
    total = int(number(gpu.findtext("fb_memory_usage/total"), "MiB"))
    used = int(number(gpu.findtext("fb_memory_usage/used"), "MiB"))
    if not 0 <= used <= total or not total:
        raise Stop("inconsistent GPU memory readings")
    return Gpu(
        uuid, driver, total, used, int(number(gpu.findtext("temperature/gpu_temp"), "C")),
        optional_watts(gpu, "gpu_power_readings/instant_power_draw", "gpu_power_readings/power_draw",
                       "power_readings/instant_power_draw", "power_readings/power_draw"),
        optional_watts(gpu, "gpu_power_readings/current_power_limit", "gpu_power_readings/enforced_power_limit",
                       "power_readings/enforced_power_limit", "power_readings/power_limit"),
        frozenset(compute_pids),
    )


def proc_values(file, keys):
    values = {}
    for line in file.read_text().splitlines():
        key, colon, raw = line.partition(":")
        if key in keys and colon:
            match = re.fullmatch(r"\s*(\d+) kB", raw)
            if match is None:
                raise Stop(f"invalid proc measurement: {key}")
            values[key] = int(match.group(1))
    if values.keys() != set(keys):
        raise Stop("required proc measurements are missing")
    return values


def output_size(output):
    used = 0
    for path in output.rglob("*"):
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            used += info.st_size
        elif not stat.S_ISDIR(info.st_mode):
            raise Stop("unexpected file type in the output directory")
    return used


def append_event(output, event, **data):
    row = {"event": event, "time_ns": time.time_ns(), **data}
    with (output / "run.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, allow_nan=False) + "\n")


def sample(output, expected=None, child=None, require_worker=False):
    gpu = read_gpu()
    mem = proc_values(Path("/proc/meminfo"), ("MemAvailable", "SwapTotal", "SwapFree"))
    swap = mem["SwapTotal"] - mem["SwapFree"]
    rss = None
    if child is not None:
        try:
            rss = proc_values(Path(f"/proc/{child.pid}/status"), ("VmHWM",))["VmHWM"]
        except (FileNotFoundError, Stop):
            if child.poll() is None:
                raise
    used = output_size(output)
    append_event(output, "resources", gpu_uuid=gpu.uuid, driver=gpu.driver, vram_used_mib=gpu.used_mib,
                 vram_total_mib=gpu.total_mib, temperature_c=gpu.temperature_c,
                 power_w=gpu.power_w, reported_power_limit_w=gpu.power_limit_w,
                 available_kib=mem["MemAvailable"], swap_kib=swap, worker_peak_rss_kib=rss,
                 output_bytes=used, compute_pids=sorted(gpu.compute_pids))

    if expected is not None and (gpu.uuid, gpu.driver, swap) != expected:
        raise Stop("GPU identity, driver, or swap usage changed")
    if (100 * gpu.used_mib >= 85 * gpu.total_mib or gpu.temperature_c >= 80
            or mem["MemAvailable"] < 3 * GIB_KIB or swap < 0
            or (rss is not None and rss >= 3 * GIB_KIB) or used >= OUTPUT_LIMIT):
        raise Stop("memory, swap, temperature, RSS, or output limit reached")
    power_limit = min(300.0, gpu.power_limit_w) if gpu.power_limit_w is not None else 300.0
    if gpu.power_w is not None and gpu.power_w > power_limit:
        raise Stop("GPU power limit exceeded")

    own = {child.pid} if child is not None else set()
    if gpu.compute_pids - own:
        raise Stop("another GPU compute process is present")
    if require_worker and gpu.compute_pids != own and child.poll() is None:
        raise Stop("GPU process inventory did not positively identify the profiling process")
    return gpu.uuid, gpu.driver, swap


def create_output(path):
    if not path.is_absolute() or path.parent != path.parent.resolve() or not path.is_relative_to("/tmp"):
        raise Stop("expected a new canonical output path under /tmp")
    parent = path.parent.stat()
    if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise Stop("output parent must be owned by the caller and have mode 0700")
    path.mkdir(mode=0o700)
    for name in ("home", "cache", "tmp"):
        (path / name).mkdir(mode=0o500)


def wait_until_exit(child, seconds):
    try:
        return child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


def finish_child(child):
    if child.poll() is None:
        child.terminate()
        if wait_until_exit(child, 1) is None:
            child.kill()
            child.wait(timeout=1)
    return child.returncode


def supervise(output, worker_command, archive, sha):
    started = time.monotonic()
    child = None
    baseline = None
    gate = output / "start-forward"
    try:
        append_event(output, "start", sha=sha, checkpoint_sha256=(
            "4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c"
        ))
        baseline = sample(output)
        with (output / "worker.log").open("xb") as log:
            child = subprocess.Popen([*worker_command, str(archive), str(output), baseline[0]],
                                     stdout=log, stderr=subprocess.STDOUT)
            while child.poll() is None:
                observed_at = time.monotonic()
                cuda_ready = (output / "cuda-ready").is_file()
                sample(output, baseline, child, require_worker=cuda_ready)
                if cuda_ready and child.poll() is None and not gate.exists():
                    gate.touch(mode=0o600, exist_ok=False)
                if wait_until_exit(child, max(0, INTERVAL - (time.monotonic() - observed_at))) is not None:
                    break
        if child.returncode != 0:
            raise Stop(f"worker exited with status {child.returncode}; see worker.log")
        if not gate.exists() or not (output / "summary.json").is_file():
            raise Stop("incomplete profiling result")
    finally:
        failed = sys.exc_info()[0] is not None
        if child is not None:
            status = finish_child(child)
            peak_kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            append_event(output, "worker_exit", returncode=status, elapsed_s=time.monotonic() - started,
                         reaped_children_peak_rss_kib=peak_kib)
            try:
                sample(output, baseline)
                if peak_kib >= 3 * GIB_KIB:
                    raise Stop("peak RSS of a reaped child reached the limit")
            except (OSError, Stop, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
                if not failed:
                    raise
                append_event(output, "postflight_failed", reason=str(exc))
    append_event(output, "complete", elapsed_s=time.monotonic() - started)


def stop_on_signal(signum, _frame):
    raise Stop(f"termination signal {signum}")


def main():
    if len(sys.argv) != 4:
        return 2
    sha, archive_arg, output_arg = sys.argv[1:]
    archive, output = Path(archive_arg), Path(output_arg)
    signal.signal(signal.SIGTERM, stop_on_signal)
    try:
        create_output(output)
    except (Stop, OSError) as exc:
        print(f"P0 stopped before setup: {exc}", file=sys.stderr)
        return 1

    os.environ.update(
        HOME=str(output / "home"), XDG_CACHE_HOME=str(output / "cache"),
        TMPDIR=str(output / "tmp"), TORCH_HOME=str(output / "cache"),
        TRITON_CACHE_DIR=str(output / "cache"), TORCHINDUCTOR_CACHE_DIR=str(output / "cache"),
    )
    resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_LIMIT, FILE_LIMIT))
    worker = Path(__file__).with_name("p0_profile.py")
    try:
        supervise(output, [sys.executable, "-s", "-B", str(worker)], archive, sha)
    except (OSError, Stop, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
        try:
            append_event(output, "stop", reason=str(exc))
        except OSError:
            pass
        print(f"P0 stopped: {exc}", file=sys.stderr)
        return 1
    print(f"P0 collection finished; local output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
