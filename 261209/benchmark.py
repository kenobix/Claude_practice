"""Measure the fixed CPU workload in fresh processes on Linux."""

import argparse
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
from time import perf_counter_ns

from reference import FullScan
from search_engine import Index


IMPLEMENTATIONS = {"index": Index, "scan": FullScan}
REPETITIONS = 5
K = 10


def workload():
    generator = random.Random(261209)
    documents = [
        (f"doc-{number:04d}", "common " + " ".join(f"t{generator.randrange(4096)}" for _ in range(47)))
        for number in range(4000)
    ]
    path = Path(__file__).with_name("fixtures") / "benchmark-queries.json"
    return documents, json.loads(path.read_text(encoding="utf-8"))


def verify_rankings(documents, queries):
    index, scan = Index(documents), FullScan(documents)
    for query in queries:
        actual, expected = index.search(query, K), scan.search(query, K)
        if [row[0] for row in actual] != [row[0] for row in expected] or any(
            not math.isclose(score, reference, rel_tol=1e-12, abs_tol=1e-12)
            for (_, score), (_, reference) in zip(actual, expected)
        ):
            raise RuntimeError(f"ranking or score differs from the full scan for {query!r}")


def run_sample(implementation, documents, queries):
    start = perf_counter_ns()
    searcher = implementation(documents)
    construction = perf_counter_ns() - start
    for query in queries * 2:
        searcher.search(query, K)
    samples = []
    for query in queries * 6:
        start = perf_counter_ns()
        searcher.search(query, K)
        samples.append(perf_counter_ns() - start)
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if line.startswith("VmHWM:"):
            return {"construction_ns": construction, "query_ns": samples, "peak_rss_kib": int(line.split()[1])}
    raise RuntimeError("the kernel did not report peak RSS")


def summarize(samples):
    times = sorted(duration for sample in samples for duration in sample["query_ns"])
    medians = [statistics.median(sample["query_ns"]) for sample in samples]
    return {
        "queries": len(times), "query_median_ns": statistics.median(times),
        "query_p95_ns": times[math.ceil(len(times) * 0.95) - 1],
        "construction_median_ns": statistics.median(sample["construction_ns"] for sample in samples),
        "peak_rss_kib": max(sample["peak_rss_kib"] for sample in samples),
        "query_median_spread": max(medians) / min(medians),
    }


def benchmark(documents, queries):
    verify_rankings(documents, queries)
    samples = {name: [] for name in IMPLEMENTATIONS}
    for _ in range(REPETITIONS):
        for name in IMPLEMENTATIONS:
            process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--sample", name],
                                     capture_output=True, text=True, timeout=20)
            if process.returncode != 0:
                raise RuntimeError(f"{name} benchmark failed: {process.stderr}")
            samples[name].append(json.loads(process.stdout))

    summaries = {name: summarize(sample) for name, sample in samples.items()}
    limits = {"query_median_ns": 0.50, "query_p95_ns": 0.80,
              "construction_median_ns": 4.00, "peak_rss_kib": 2.00}
    ratios = {stat: summaries["index"][stat] / summaries["scan"][stat] for stat in limits}
    if any(row["query_median_spread"] > 2.0 for row in summaries.values()):
        status = "inconclusive"
    else:
        status = "pass" if all(ratios[stat] <= limit for stat, limit in limits.items()) else "fail"
    return {"status": status, "verified_queries": len(queries), "python": sys.version.split()[0],
            "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "summaries": summaries, "ratios": ratios, "limits": limits, "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", choices=IMPLEMENTATIONS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("this benchmark uses Linux peak RSS in KiB")
    if not args.sample:
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    documents, queries = workload()
    if args.sample:
        result = run_sample(IMPLEMENTATIONS[args.sample], documents, queries)
    else:
        result = benchmark(documents, queries)
    print(json.dumps(result))
    return int(result.get("status", "pass") != "pass")


if __name__ == "__main__":
    sys.exit(main())
