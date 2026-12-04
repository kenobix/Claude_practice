"""Command-line entry point for solving a shift problem JSON file."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .baselines import MAX_TIME_SECONDS
from .cp_sat import NUM_WORKERS, RANDOM_SEED, SolverUnavailable, solve_cp_sat
from .schema import SchemaError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path)
    parser.add_argument("--solver", choices=("cp-sat",), default="cp-sat")
    parser.add_argument("--time-limit-seconds", type=float, default=MAX_TIME_SECONDS)
    args = parser.parse_args()
    try:
        problem_json = args.problem.read_text(encoding="utf-8")
        result = solve_cp_sat(problem_json, time_limit_seconds=args.time_limit_seconds)
    except (OSError, UnicodeError, SchemaError, SolverUnavailable, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        **asdict(result),
        "settings": {
            "solver": args.solver,
            "random_seed": RANDOM_SEED,
            "num_workers": NUM_WORKERS,
            "time_limit_seconds": args.time_limit_seconds,
        },
    }, allow_nan=False))


if __name__ == "__main__":
    main()
