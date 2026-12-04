"""Reproducible synthetic inputs and measurements for the optimization lab."""

import json
import os
import platform
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import monotonic

from .report import ReportError, run_solver
from .schema import load_problem


BENCHMARK_SEED = 261204
SHORT_LIMIT_SECONDS = 2.0
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
ALL_METHODS = ("brute-force", "greedy", "cp-sat")
SCALED_METHODS = ("greedy", "cp-sat")


def synthetic_problem(
    employees: int, days: int, shifts: int, *, seed: int, zero_optimum: bool = False
) -> dict:
    """Plant a feasible roster, then add alternatives with a fixed random seed."""
    random = Random(seed)
    day_ids = [f"D{day + 1:02d}" for day in range(days)]
    shift_ids = [f"S{shift + 1}" for shift in range(shifts)]
    minutes = [240, 360, 480][:shifts]
    demand = employees // (shifts + 1)
    planted = {}
    required_minutes = [0] * employees
    for day in day_ids:
        roster = random.sample(range(employees), demand * shifts)
        for index, employee in enumerate(roster):
            shift = index // demand
            planted[employee, day] = shift
            required_minutes[employee] += minutes[shift]

    rows = []
    for employee in range(employees):
        availability = []
        preferences = []
        for day in day_ids:
            assigned = planted.get((employee, day))
            for index, shift in enumerate(shift_ids):
                if index == assigned or random.random() < 0.85:
                    availability.append({"day": day, "shift_id": shift})
            if not zero_optimum or assigned is None:
                preferences.append({"day": day, "weight": random.randrange(0, 51)})
        # Small zero-optimum cases keep more time for greedy; the larger model has tight workloads.
        slack = 480 * days if zero_optimum else 0
        rows.append(
            {
                "id": f"E{employee + 1:02d}",
                "max_minutes": required_minutes[employee] + slack,
                "availability": availability,
                "day_off": preferences,
            }
        )
    return {
        "schema_version": 1,
        "days": day_ids,
        "shifts": [{"id": shift, "minutes": size} for shift, size in zip(shift_ids, minutes)],
        "slots": [
            {"day": day, "shift_id": shift, "required": demand}
            for day in day_ids
            for shift in shift_ids
        ],
        "employees": rows,
    }


def make_unavailable(
    problem_json: str, employee_id: str, day: str, shift_id: str
) -> str:
    """Remove exactly one previously available assignment from a validated input."""
    problem = load_problem(problem_json)
    employee = problem.employees.get(employee_id)
    if employee is None or (day, shift_id) not in employee.availability:
        raise ValueError("expected an existing available employee, day and shift")
    payload = json.loads(problem_json)
    row = next(employee for employee in payload["employees"] if employee["id"] == employee_id)
    row["availability"].remove({"day": day, "shift_id": shift_id})
    return _encode(payload)


def _encode(payload: dict) -> str:
    return json.dumps(payload, indent=2, allow_nan=False) + "\n"


def _measure(problem_json: str, preparation_seconds: float, methods: tuple[str, ...]) -> dict:
    problem = load_problem(problem_json)
    return {
        "input_sha256": sha256(problem_json.encode("utf-8")).hexdigest(),
        "input_json": problem_json,
        "dimensions": {
            "employees": len(problem.employees),
            "days": len(problem.days),
            "shifts": len(problem.shift_minutes),
            "slots": len(problem.demand),
            "variables": sum(len(employee.availability) for employee in problem.employees.values()),
        },
        "preparation_seconds": preparation_seconds,
        "runs": {solver: run_solver(problem_json, solver) for solver in methods},
    }


def _compare_solutions(before: dict, after: dict) -> dict:
    if before["assignments"] is None or after["assignments"] is None:
        return {"removed": None, "added": None, "objective_delta": None}
    before_rows = {
        (row["employee_id"], row["day"], row["shift_id"]) for row in before["assignments"]
    }
    after_rows = {
        (row["employee_id"], row["day"], row["shift_id"]) for row in after["assignments"]
    }
    return {
        "removed": sorted(before_rows - after_rows),
        "added": sorted(after_rows - before_rows),
        "objective_delta": after["objective"] - before["objective"],
    }


def _expect(result: dict, status: str, objective: int | None) -> None:
    if (result["status"], result["objective"]) != (status, objective):
        raise ReportError(f"benchmark expected {status} with objective {objective}")


def measure_benchmark() -> dict:
    """Run the fixed cases in sequence, checking candidates before returning evidence."""
    cases = {}
    for name in ("tiny", "greedy_trap", "all_unavailable"):
        start = monotonic()
        raw = (FIXTURES / f"{name}.json").read_bytes().decode("utf-8")
        case = _measure(raw, monotonic() - start, ALL_METHODS)
        if name == "all_unavailable":
            _expect(case["runs"]["brute-force"], "INFEASIBLE", None)
            _expect(case["runs"]["cp-sat"], "INFEASIBLE", None)
            _expect(case["runs"]["greedy"], "SEARCH_FAILED", None)
        else:
            _expect(case["runs"]["brute-force"], "OPTIMAL", 0)
            _expect(case["runs"]["cp-sat"], "OPTIMAL", 0)
        cases[name] = case
    _expect(cases["tiny"]["runs"]["greedy"], "FEASIBLE", 0)
    _expect(cases["greedy_trap"]["runs"]["greedy"], "SEARCH_FAILED", None)

    start = monotonic()
    tiny_16 = synthetic_problem(4, 2, 2, seed=BENCHMARK_SEED, zero_optimum=True)
    for employee in tiny_16["employees"]:
        employee["availability"] = [
            {"day": slot["day"], "shift_id": slot["shift_id"]} for slot in tiny_16["slots"]
        ]
    raw = _encode(tiny_16)
    cases["tiny_16"] = _measure(raw, monotonic() - start, ALL_METHODS)
    _expect(cases["tiny_16"]["runs"]["brute-force"], "OPTIMAL", 0)
    _expect(cases["tiny_16"]["runs"]["cp-sat"], "OPTIMAL", 0)
    _expect(cases["tiny_16"]["runs"]["greedy"], "FEASIBLE", 0)

    start = monotonic()
    small = synthetic_problem(8, 7, 2, seed=BENCHMARK_SEED, zero_optimum=True)
    raw = _encode(small)
    cases["small"] = _measure(raw, monotonic() - start, SCALED_METHODS)
    _expect(cases["small"]["runs"]["cp-sat"], "OPTIMAL", 0)
    start = monotonic()
    slot = small["slots"][0]
    for employee in small["employees"]:
        employee["availability"] = [
            ref
            for ref in employee["availability"]
            if (ref["day"], ref["shift_id"]) != (slot["day"], slot["shift_id"])
        ]
    raw = _encode(small)
    cases["small_infeasible"] = _measure(raw, monotonic() - start, SCALED_METHODS)
    _expect(cases["small_infeasible"]["runs"]["cp-sat"], "INFEASIBLE", None)
    _expect(cases["small_infeasible"]["runs"]["greedy"], "SEARCH_FAILED", None)

    start = monotonic()
    raw = _encode(synthetic_problem(20, 14, 3, seed=BENCHMARK_SEED))
    cases["medium"] = _measure(raw, monotonic() - start, SCALED_METHODS)
    short_run = run_solver(raw, "cp-sat", time_limit_seconds=SHORT_LIMIT_SECONDS)
    if short_run["status"] not in {"FEASIBLE", "OPTIMAL", "UNKNOWN"}:
        raise ReportError("unexpected solver result for the planted medium benchmark")
    if cases["medium"]["runs"]["cp-sat"]["status"] not in {"FEASIBLE", "OPTIMAL", "UNKNOWN"}:
        raise ReportError("unexpected solver result for the planted medium benchmark")

    start = monotonic()
    old = cases["tiny"]
    blocked = ("B", "D1", "early")
    changed_json = make_unavailable(old["input_json"], *blocked)
    changed = _measure(changed_json, monotonic() - start, ("cp-sat",))
    _expect(changed["runs"]["cp-sat"], "OPTIMAL", 2)
    if changed["input_sha256"] == old["input_sha256"]:
        raise ReportError("the changed input has the original SHA-256")
    changes = _compare_solutions(old["runs"]["cp-sat"], changed["runs"]["cp-sat"])
    return {
        "environment": {
            "python": platform.python_version(),
            "ortools": version("ortools"),
            "platform": platform.platform(),
            "generation_seed": BENCHMARK_SEED,
        },
        "cases": cases,
        "time_limited": {
            "input_sha256": cases["medium"]["input_sha256"],
            "run": short_run,
        },
        "re_solve": {
            "before_case": "tiny",
            "before_input_sha256": old["input_sha256"],
            "new_unavailability": blocked,
            "after": changed,
            **changes,
        },
    }


def write_benchmark(output: Path) -> None:
    """Publish one complete file only after all checks, without replacing prior evidence."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"benchmark output already exists: {output}")
    measured = measure_benchmark()
    with TemporaryDirectory(dir=output.parent) as staging:
        temporary = Path(staging) / "benchmark.json"
        temporary.write_text(_encode(measured), encoding="utf-8")
        os.link(temporary, output)
