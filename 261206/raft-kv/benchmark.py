"""CPU benchmark of the fixed simulations and their single-node reference."""

import argparse
import json
import math
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
from time import perf_counter_ns

from tests.audit import dictionary
from tests.contract import NODES, NORMAL_KV, PARTITION_KV, SEED


MIN_MEMORY_KIB = 3 * 1024**2
MAX_BYTES = 2 * 1024**3
TIME_LIMIT = 120
WARMUPS, REPEATS = 3, 20


def limits():
    available = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:")))
    if available < MIN_MEMORY_KIB:
        raise RuntimeError("available memory below 3 GiB")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    hard = MAX_BYTES if hard == resource.RLIM_INFINITY else min(hard, MAX_BYTES)
    resource.setrlimit(resource.RLIMIT_AS, (hard, hard))
    return {"logical_cpu": cpu, "available_kib": available}


def simulation_metrics(cluster, mode):
    logs = {node: () for node in NODES}
    local_commit = dict.fromkeys(NODES, 0)
    submit_at = {}
    commit_at = {}
    replies = []
    leaders = []
    messages = maximum = 0
    for event in cluster.trace:
        node, kind, tick = event["node"], event["kind"], event["time"]
        if kind == "submit":
            submit_at[event["command"][0]] = tick
        elif kind == "send":
            messages += 1
        elif kind == "leader":
            leaders.append((node, event["term"], tick))
        elif kind in ("save", "restart"):
            if kind == "restart":
                local_commit[node] = 0
            logs[node] = event["log"]
            maximum = max(maximum, len(logs[node]) - local_commit[node])
        elif kind == "commit":
            local_commit[node] = event["index"]
            if event["via"] is None:
                for _, command in logs[node][:event["index"]]:
                    commit_at.setdefault(command[0], tick)
        elif kind == "ack":
            replies.append(event["request"])
    partition_time = next((e["time"] for e in cluster.trace if e["kind"] == "link" and not e["up"]), None)
    reelection = None
    if mode == "partition":
        reelection = next(tick for node, _, tick in leaders if node != "A" and tick > partition_time) - partition_time
    return {"ticks_to_commit": {request: commit_at[request] - submit_at[request] for request in replies},
            "first_election_ticks": leaders[0][2], "reelection_ticks": reelection,
            "attempted_rpc": messages, "successful_operations": len(replies),
            "rpc_per_success": messages / len(replies), "max_uncommitted_entries": maximum,
            "events": cluster.processed}


def worker(engine, mode):
    environment = limits()
    expected = NORMAL_KV if mode == "normal" else PARTITION_KV
    if engine == "raft":
        from tests.audit import Audit
        from tests.scenarios import normal, partitioned

        call = normal if mode == "normal" else partitioned
        first = call()
        snapshots = {node: first.snapshot(node) for node in NODES}
        Audit().check(first.trace, snapshots)
        if not all(view["kv"] == expected for view in snapshots.values()):
            raise RuntimeError("fixed simulation differs from expected KV")
        virtual = simulation_metrics(first, mode)
        del first
    else:
        writes = (("base", "put", "base", "v1"), ("temp", "put", "temp", "v2"),
                  ("remove", "delete", "temp", None)) if mode == "normal" else (
                      ("base", "put", "base", "v1"), ("new", "put", "new", "v2"),
                      ("delete", "delete", "base", None))

        def call():
            return dictionary(writes)

        if call() != expected:
            raise RuntimeError("reference workload differs from expected KV")
        virtual = None

    for _ in range(WARMUPS):
        call()
    samples = []
    for _ in range(REPEATS):
        start = perf_counter_ns()
        result = call()
        samples.append((perf_counter_ns() - start) / 1e6)
        del result
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if rss * 1024 > MAX_BYTES:
        raise RuntimeError("maximum RSS exceeded 2 GiB")
    return {**environment, "mode": mode, "engine": engine, "virtual": virtual,
            "median_ms": statistics.median(samples), "p95_ms": sorted(samples)[math.ceil(.95 * REPEATS) - 1],
            "max_rss_kib": rss, "samples_ms": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, metavar=("ENGINE", "MODE"))
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(*args.worker)))
        return
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1")
    results = []
    for mode in ("normal", "partition"):
        for engine in ("raft", "dictionary"):
            command = [sys.executable, "-B", __file__, "--worker", engine, mode]
            run = subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE,
                                 text=True, timeout=TIME_LIMIT)
            results.append(json.loads(run.stdout))
    print(json.dumps({"seed": SEED, "warmups": WARMUPS, "trials": REPEATS,
                      "results": results}, indent=2))


if __name__ == "__main__":
    main()
