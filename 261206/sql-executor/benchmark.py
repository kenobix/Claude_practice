"""Compare physical execution strategies with a bounded Linux CPU benchmark."""

import argparse
from collections import Counter
from contextlib import closing
import json
import math
import os
from pathlib import Path
import platform
import random
import resource
import sqlite3
import statistics
import subprocess
import sys
from time import perf_counter, perf_counter_ns

from mini_sql import Database, parse
from tests.reference import load, select


SEED = 20261206
WARMUPS, REPEATS = 2, 15
TIME_LIMIT = 120
MIN_MEMORY_KIB = 3 * 1024**2
MAX_BYTES = 2 * 1024**3
SCHEMA = [("k", int), ("payload", int)]
FILTER_SQL = "SELECT payload FROM a WHERE k = 0"
JOIN_SQL = "SELECT a.payload, b.payload FROM a INNER JOIN b ON a.k = b.k"
METHODS = {"lookup": ("scan", "index"), "join": ("nested", "hash")}
PLAN_OPERATOR = {"scan": "TableScan", "index": "IndexLookup",
                 "nested": "NestedLoopJoin", "hash": "HashJoin"}


def available_memory():
    mem = Path("/proc/meminfo").read_text().splitlines()
    available = int(next(line.split()[1] for line in mem if line.startswith("MemAvailable:")))
    if available < MIN_MEMORY_KIB:
        raise RuntimeError("available memory below 3 GiB")
    return available


def apply_worker_limits():
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    hard = MAX_BYTES if hard == resource.RLIM_INFINITY else min(hard, MAX_BYTES)
    resource.setrlimit(resource.RLIMIT_AS, (hard, hard))
    return cpu


def generate(case, size, concentrated):
    rng = random.Random(SEED)
    head = size * concentrated // 100

    def rows():
        keys = [0] * head + list(range(1, size - head + 1))
        rng.shuffle(keys)
        return [(key, rng.randrange(32)) for key in keys]

    tables = {"a": rows()}
    if case == "join":
        tables["b"] = rows()
    return tables


def register(rows):
    db = Database()
    for name, table in rows.items():
        db.add_table(name, SCHEMA, table)
    return db


def timed(call, *args, **kwargs):
    start = perf_counter_ns()
    value = call(*args, **kwargs)
    return value, (perf_counter_ns() - start) / 1_000_000


def summary(samples):
    return {"median": statistics.median(samples),
            "p95": sorted(samples)[math.ceil(0.95 * len(samples)) - 1]}


def verify(connection, sql, actual, output_count):
    expected = select(connection, sql)
    if len(actual) != output_count or Counter(actual) != Counter(expected):
        raise RuntimeError("benchmark query did not match expected size and SQLite multiset")


def worker(case, size, concentration, method):
    available = available_memory()
    cpu = apply_worker_limits()
    sql = JOIN_SQL if case == "join" else FILTER_SQL
    concentrated_rows = size * concentration // 100
    output_count = concentrated_rows if case == "lookup" else concentrated_rows**2 + size - concentrated_rows
    names = ("generate", "catalog", "index_build", "parse", "plan", "execute", "verify")
    samples = {name: [] for name in names}
    for iteration in range(WARMUPS + REPEATS):
        data, generation_ms = timed(generate, case, size, concentration)
        db, catalog_ms = timed(register, data)
        build_ms = None
        if method == "index":
            _, build_ms = timed(db.create_index, "a", "k")
        query, parse_ms = timed(parse, sql)
        plan, plan_ms = timed(db.plan, query,
                              access="scan" if method == "scan" else "auto",
                              join=method if case == "join" else "auto")
        if PLAN_OPERATOR[method] not in plan.explain():
            raise RuntimeError(f"wrong physical operator for {method}")
        actual, execute_ms = timed(plan.execute)
        with closing(sqlite3.connect(":memory:")) as ref:
            for name, rows in data.items():
                load(ref, name, SCHEMA, rows)
            _, verify_ms = timed(verify, ref, sql, actual, output_count)
        if iteration >= WARMUPS:
            for name, value in zip(names, (generation_ms, catalog_ms, build_ms, parse_ms,
                                           plan_ms, execute_ms, verify_ms)):
                if value is not None:
                    samples[name].append(value)
        # Release per-trial data before generating the next input.
        del actual, plan, db, data, rows
    rss_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if rss_kib * 1024 > MAX_BYTES:
        raise RuntimeError("maximum RSS exceeded 2 GiB")
    result = {
        "case": case, "rows_per_input": size, "concentration_percent": concentration,
        "method": method, "output_rows": output_count, "rss_mib": rss_kib / 1024,
        "available_kib": available, "cpu": cpu,
        "ms": {name: summary(values) for name, values in samples.items() if values},
    }
    if case == "lookup":
        result["filter_input_rows"] = size if method == "scan" else output_count
    elif method == "nested":
        result["key_comparisons"] = size**2  # This fixture has no NULL keys.
    return result


def suite():
    end = perf_counter() + TIME_LIMIT
    available = available_memory()
    results = []
    for case, sizes, percentages in (("lookup", (1000, 10000), (1, 50)),
                                     ("join", (80, 300), (0, 80))):
        for size in sizes:
            for percent in percentages:
                for method in METHODS[case]:
                    remaining = end - perf_counter()
                    if remaining <= 0:
                        raise TimeoutError("CPU benchmark exceeded 120 seconds")
                    command = [sys.executable, "-B", __file__, "--worker",
                               case, str(size), str(percent), method]
                    execution = subprocess.run(command, timeout=remaining, check=True,
                                               capture_output=True, text=True)
                    results.append(json.loads(execution.stdout))
    return {
        "seed": SEED, "warmups": WARMUPS, "repetitions": REPEATS,
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "initial_available_kib": available, "elapsed_seconds": TIME_LIMIT - (end - perf_counter()),
        "rss_limit_mib": MAX_BYTES // 1024**2, "seconds_limit": TIME_LIMIT, "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=4, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker is None:
        result = suite()
    else:
        case, size, percent, method = args.worker
        result = worker(case, int(size), int(percent), method)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
