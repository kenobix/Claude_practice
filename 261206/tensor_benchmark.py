"""Run the frozen CPU tensor workload in isolated, budgeted subprocesses."""

import argparse
from itertools import product
import json
import math
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
from time import monotonic, perf_counter_ns

from autodiff_lab.tensor import Tensor
from tensor_tests.reference import affine, fixture, squared_gradients, squared_loss


SHAPES = [(8, 6, 4), (48, 32, 24)]
PHASES = ["forward", "backward", "total"]
WARMUP, REPEATS = 3, 20
MIN_MEMORY_KIB = 3 * 1024 * 1024
MAX_RSS_KIB = 2 * 1024 * 1024
TIME_LIMIT = 120
SCRIPT = Path(__file__).resolve()


def flat(rows):
    return tuple(value for row in rows for value in row)


def prepare(engine, shape):
    m, n, p = shape
    left, right, bias = fixture(*shape)
    if engine == "reference":
        def forward():
            values = affine(left, right, bias)
            return squared_loss(values), values

        def backward(state):
            return squared_gradients(left, right, state[1])

        def gradient_values(result):
            a, b, c = result
            return flat(a), flat(b), tuple(c)

        def score(state):
            return state[0]

    else:
        if engine == "tensor":
            a = Tensor(flat(left), (m, n))
            b = Tensor(flat(right), (n, p))
            c = Tensor(bias, (p,))

            def score(state):
                return state.data[0]

            def gradient_values(_):
                return a.grad, b.grad, c.grad

        else:
            import torch
            torch.set_num_threads(1)
            torch.set_num_interop_threads(1)
            options = {"device": "cpu", "dtype": torch.float64, "requires_grad": True}
            a, b, c = (torch.tensor(data, **options) for data in (left, right, bias))

            def score(state):
                return state.item()

            def gradient_values(_):
                return tuple(tuple(node.grad.flatten().tolist()) for node in (a, b, c))

        def forward():
            out = a @ b + c
            return (out * out).sum()

        def backward(state):
            state.backward()

    def reset():
        if engine == "torch":
            for node in (a, b, c):
                node.grad = None

    return forward, backward, score, gradient_values, reset


def check_result(shape, forward, backward, score, gradient_values, reset):
    left, right, bias = fixture(*shape)
    values = affine(left, right, bias)
    x, y, z = squared_gradients(left, right, values)
    expected = (squared_loss(values), *flat(x), *flat(y), *z)
    reset()
    state = forward()
    gradients = gradient_values(backward(state))
    actual = (score(state), *(g for group in gradients for g in group))
    if not all(math.isclose(a, b, abs_tol=1e-6, rel_tol=1e-5)
               for a, b in zip(actual, expected, strict=True)):
        raise ValueError("measured workload does not match the independent reference")


def worker(engine, phase, shape):
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    forward, backward, score, gradient_values, reset = prepare(engine, shape)
    check_result(shape, forward, backward, score, gradient_values, reset)
    samples = []
    for _ in range(WARMUP + REPEATS):
        reset()
        if phase == "backward":
            state = forward()
        start = perf_counter_ns()
        if phase != "backward":
            state = forward()
        if phase != "forward":
            backward(state)
        samples.append((perf_counter_ns() - start) / 1_000_000)
        del state
    readings = sorted(samples[WARMUP:])
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if rss > MAX_RSS_KIB:
        raise RuntimeError("peak process RSS exceeded 2 GiB")
    return {"engine": engine, "phase": phase, "shape_mnp": shape, "logical_cpu": cpu,
            "median_ms": statistics.median(readings),
            "p95_ms": readings[math.ceil(0.95 * len(readings)) - 1],
            "max_rss_mib": rss / 1024, "samples_ms": readings}


def proc_value(filename, key):
    for line in Path(filename).read_text().splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1])
    raise RuntimeError(f"{key} unavailable")


def collect(python, engine, phase, shape):
    available = proc_value("/proc/meminfo", "MemAvailable")
    if available < MIN_MEMORY_KIB:
        raise RuntimeError("at least 3 GiB available memory required before each case")
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONNOUSERSITE="1")
    command = [python, "-B", str(SCRIPT), "--worker", engine, phase, *map(str, shape)]
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True) as child:
        try:
            deadline = monotonic() + TIME_LIMIT
            while True:
                left = deadline - monotonic()
                if left <= 0:
                    raise TimeoutError("CPU benchmark exceeded 120 seconds")
                try:
                    output, diagnostic = child.communicate(timeout=min(left, 0.05))
                    break
                except subprocess.TimeoutExpired:
                    try:
                        rss = proc_value(f"/proc/{child.pid}/status", "VmRSS")
                    except (FileNotFoundError, RuntimeError):
                        # A terminating child may have no resident process image.
                        continue
                    if rss > MAX_RSS_KIB:
                        raise RuntimeError("CPU benchmark RSS exceeded 2 GiB")
            if child.returncode:
                raise RuntimeError(diagnostic.strip() or f"worker exited {child.returncode}")
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()
    measurement = json.loads(output)
    measurement["start_available_mib"] = available / 1024
    return measurement


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--torch-python", help="Python executable from the already available CPU reference environment")
    parser.add_argument("--worker", nargs=5, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        engine, phase, *shape = args.worker
        print(json.dumps(worker(engine, phase, tuple(map(int, shape)))))
        return

    engines = [("tensor", sys.executable), ("reference", sys.executable)]
    if args.torch_python:
        engines.append(("torch", args.torch_python))
    runs = [collect(python, name, phase, shape)
            for shape, phase, (name, python) in product(SHAPES, PHASES, engines)]
    print(json.dumps({"seed": 206, "warmup": WARMUP, "repeats": REPEATS, "runs": runs},
                     indent=2))


if __name__ == "__main__":
    main()
