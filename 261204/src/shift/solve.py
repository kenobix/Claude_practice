"""Solve a shift JSON fixture or record the reproducible benchmark."""

import argparse
import json
from pathlib import Path

from .baselines import MAX_TIME_SECONDS
from .benchmark import write_benchmark
from .cp_sat import SolverUnavailable
from .report import SOLVERS, run_solver


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("problem", type=Path, nargs="?")
    mode.add_argument("--benchmark", type=Path, metavar="OUTPUT_JSON")
    parser.add_argument("--solver", choices=tuple(SOLVERS), default="cp-sat")
    parser.add_argument("--time-limit-seconds", type=float, default=MAX_TIME_SECONDS)
    args = parser.parse_args()
    try:
        if args.benchmark is not None:
            if args.solver != "cp-sat" or args.time_limit_seconds != MAX_TIME_SECONDS:
                parser.error("--benchmark uses its own fixed solvers and time limits")
            write_benchmark(args.benchmark)
            return
        problem_json = args.problem.read_bytes().decode("utf-8")
        result = run_solver(problem_json, args.solver, time_limit_seconds=args.time_limit_seconds)
    except (OSError, SolverUnavailable, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
