"""Reproducible CPU benchmark. NumPy is an optional, existing dependency."""

import argparse
from dataclasses import asdict
from itertools import product
import json
import math
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

from runtime import Linear, compile_graph, quantize
from tests.reference import (ATOL, BATCHES, MAX_QUANT_ERROR, MIN_TOP_MARGIN, RTOL, SEED,
                             WIDTHS, fixture, flatten, forward, near_tie, quantized_layers, ranking)
from tests.workload import STAGES, model, packed_model


WARMUP, REPEATS = 3, 20
MIN_AVAILABLE_KIB = 3 * 1024**2
LIMIT_BYTES = 2 * 1024**3
TIMEOUT_SECONDS = 120
THREAD_ENV = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
              "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS")


def available_kib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    raise RuntimeError("Linux MemAvailable was not reported")


def pinned_worker():
    available = available_kib()
    if available < MIN_AVAILABLE_KIB:
        raise RuntimeError("benchmark needs at least 3 GiB available RAM")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    _, limit = resource.getrlimit(resource.RLIMIT_AS)
    limit = LIMIT_BYTES if limit == resource.RLIM_INFINITY else min(LIMIT_BYTES, limit)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    return {"logical_cpu": cpu, "available_before_kib": available}


def timed(call):
    started = perf_counter_ns()
    result = call()
    return result, (perf_counter_ns() - started) / 1e6


def run_samples(call):
    for _ in range(WARMUP):
        call()
    samples = [timed(call)[1] for _ in range(REPEATS)]
    return {"median_ms": median(samples),
            "p95_ms": sorted(samples)[math.ceil(0.95 * REPEATS) - 1],
            "samples_ms": samples}


def numpy_kernels(np):
    def linear(source, dest, batch, weights, bias, ins, outs):
        x = np.frombuffer(source, dtype=np.float32).reshape(batch, ins)
        w = np.frombuffer(weights, dtype=np.float32).reshape(outs, ins)
        target = np.frombuffer(dest, dtype=np.float32).reshape(batch, outs)
        np.matmul(x, w.T, out=target)
        np.add(target, np.frombuffer(bias, dtype=np.float32), out=target)

    def relu(source, dest):
        np.maximum(np.frombuffer(source, dtype=np.float32), np.float32(0),
                   out=np.frombuffer(dest, dtype=np.float32))

    return linear, relu


def assert_logits(actual, expected):
    for value, reference in zip(actual, expected, strict=True):
        if abs(value - reference) > ATOL + abs(reference) * RTOL or not math.isfinite(value):
            raise RuntimeError("inference differs from the independent reference")


def worker(engine, batch, encoding, reuse):
    env = pinned_worker()
    inputs, layers = fixture(batch)
    flat_inputs = flatten(inputs)
    encoded = encoding == "int8"
    np_version = None
    if engine == "numpy":
        import numpy as np
        kernels = numpy_kernels(np)
        np_version = np.__version__

    def prepare():
        if engine == "reference":
            return lambda: tuple(flatten(forward(inputs, layers)[-1])), None, 0
        nodes = packed_model(layers) if encoded else model(layers)
        plan = compile_graph(batch, WIDTHS[0], nodes, ["logits"], reuse=reuse)
        # Both kernels use the same input conversion, slot execution and output copy.
        if engine == "numpy":
            def run():
                return plan._run(flat_inputs, *kernels)["logits"]
        else:
            def run():
                return plan.run(flat_inputs)["logits"]
        storage = sum(node.weights.storage_bytes for node in nodes if isinstance(node, Linear))
        return run, asdict(plan.stats), storage

    (call, stats, storage), setup_ms = timed(prepare)
    first, first_ms = timed(call)
    baseline = forward(inputs, layers)[-1]
    expected = forward(inputs, quantized_layers(layers))[-1] if encoded else baseline
    assert_logits(first, flatten(expected))
    classes = WIDTHS[-1]
    predicted = [ranking(first[offset:offset + classes])[0] for offset in range(0, len(first), classes)]
    indices = [ranking(row) for row in baseline]
    top_hits = sum(a == b[0] for a, b in zip(predicted, indices, strict=True))
    margin = min(row[order[0]] - row[order[1]] for order, row in zip(indices, baseline, strict=True))
    error = max(abs(a - b) for a, b in zip(first, flatten(baseline), strict=True))
    if encoded and (top_hits != batch or margin <= MIN_TOP_MARGIN or error > MAX_QUANT_ERROR):
        raise RuntimeError("quantized output failed I3")
    return {**env, "engine": engine, "batch": batch, "encoding": encoding,
            "reuse": reuse, "numpy": np_version, "prepare_ms": setup_ms, "first_ms": first_ms,
            **run_samples(call), **rss(), "buffers": stats, "weight_storage_bytes": storage or None,
            "max_abs_logit_error": error, "top1_hits": top_hits, "min_top_margin": margin}


def rss():
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if value * 1024 > LIMIT_BYTES:
        raise RuntimeError("maximum RSS exceeded 2 GiB")
    return {"max_rss_kib": value}


def transformations():
    env = pinned_worker()
    _, layers = fixture(1)
    weights = [node.weights for node in model(layers) if isinstance(node, Linear)]

    def pack():
        return [quantize(weight) for weight in weights]

    packed, pack_ms = timed(pack)

    def unpack():
        return [weight._values() for weight in packed]

    restored, restore_ms = timed(unpack)
    expected = quantized_layers(layers)
    for array, (rows, _) in zip(restored, expected, strict=True):
        if list(array) != flatten(rows):
            raise RuntimeError("decoded model differs from independent reference")
    return {**env, "quantize": {"first_ms": pack_ms, **run_samples(pack)},
            "restore": {"first_ms": restore_ms, **run_samples(unpack)},
            "largest_restored_weight_bytes": max(len(values) * values.itemsize for values in restored),
            **rss()}


def near_tie_report():
    inputs, layers = near_tie()
    full = compile_graph(1, 2, model(layers), ["hidden1"]).run(flatten(inputs))["hidden1"]
    packed = compile_graph(1, 2, packed_model(layers), ["hidden1"]).run(flatten(inputs))["hidden1"]
    return {"float32": full, "restored": packed, "float32_ranking": ranking(full),
            "restored_ranking": ranking(packed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--numpy", action="store_true", help="compare with the installed NumPy")
    worker_args = parser.add_mutually_exclusive_group()
    worker_args.add_argument("--worker", nargs=4, metavar=("ENGINE", "BATCH", "ENCODING", "REUSE"))
    worker_args.add_argument("--transforms", action="store_true")
    args = parser.parse_args()
    if args.worker:
        engine, batch, encoding, reuse = args.worker
        print(json.dumps(worker(engine, int(batch), encoding, reuse == "yes")))
        return
    if args.transforms:
        print(json.dumps(transformations()))
        return

    command = [sys.executable, "-B", str(Path(__file__).resolve())]
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", **dict.fromkeys(THREAD_ENV, "1"))

    def child(*argv):
        return json.loads(subprocess.run(command + list(argv), env=env, check=True,
                                         stdout=subprocess.PIPE, text=True,
                                         timeout=TIMEOUT_SECONDS).stdout)

    engines = ("python", "numpy") if args.numpy else ("python",)
    rows = []
    for batch in BATCHES:
        rows.append(child("--worker", "reference", str(batch), "float32", "no"))
        for engine, encoding, reuse in product(engines, ("float32", "int8"), ("no", "yes")):
            rows.append(child("--worker", engine, str(batch), encoding, reuse))
    print(json.dumps({"fixture_seed": SEED, "widths": WIDTHS, "python": platform.python_version(),
                      "machine": platform.machine(), "warmups": WARMUP, "repeats": REPEATS,
                      "inference": rows, "weights": child("--transforms"),
                      "near_tie": near_tie_report()}, indent=2))


if __name__ == "__main__":
    main()
