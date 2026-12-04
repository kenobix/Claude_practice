"""Exhaustive and greedy baselines for the shift assignment problem."""

import json
import sys
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired
from time import monotonic
from typing import Literal, TypedDict

from .checker import check_assignment
from .schema import SchemaError, load_problem

MAX_VARIABLES = 16
MAX_TIME_SECONDS = 30.0

Status = Literal["OPTIMAL", "INFEASIBLE", "FEASIBLE", "UNKNOWN", "SEARCH_FAILED"]
StopReason = Literal["candidate_limit", "time_limit", "unfilled_slot", "checker_rejected"]
Method = Literal["brute_force", "greedy"]


class Assignment(TypedDict):
    employee_id: str
    day: str
    shift_id: str


@dataclass(frozen=True)
class SearchResult:
    status: Status
    assignments: list[Assignment] | None = None
    objective: int | None = None
    candidates_checked: int = 0
    stop_reason: StopReason | None = None


def brute_force(
    problem_json: str, *, time_limit_seconds: float = MAX_TIME_SECONDS
) -> SearchResult:
    """Check all subsets of available assignments unless a search limit is reached."""
    return _bounded_search("brute_force", problem_json, time_limit_seconds)


def greedy(problem_json: str, *, time_limit_seconds: float = MAX_TIME_SECONDS) -> SearchResult:
    """Fill slots in ID order, ranking eligible employees by weight and ID."""
    return _bounded_search("greedy", problem_json, time_limit_seconds)


def _bounded_search(method: Method, problem_json: str, time_limit_seconds: float) -> SearchResult:
    if type(time_limit_seconds) not in (int, float) or not 0 <= time_limit_seconds <= MAX_TIME_SECONDS:
        raise ValueError(f"time_limit_seconds must be between 0 and {MAX_TIME_SECONDS:g}")
    if not isinstance(problem_json, str):
        raise SchemaError("problem: expected JSON text")

    deadline = monotonic() + time_limit_seconds
    timed_out = SearchResult("UNKNOWN", stop_reason="time_limit")
    if time_limit_seconds == 0:
        return timed_out

    raw = problem_json.encode("utf-8", errors="surrogatepass")
    if monotonic() >= deadline:
        return timed_out

    # The worker allows the parent to stop a running parser or checker at the deadline.
    command = [sys.executable, "-E", "-S", "-B", "-m", "shift.baselines", method]
    with Popen(command, cwd=Path(__file__).resolve().parents[1], stdin=PIPE, stdout=PIPE) as worker:
        try:
            output, _ = worker.communicate(raw, timeout=max(0, deadline - monotonic()))
        except TimeoutExpired:
            return timed_out
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.wait()

    if monotonic() >= deadline:
        return timed_out
    if worker.returncode:
        raise RuntimeError(f"{method} worker exited with status {worker.returncode}")
    response = json.loads(output.decode("utf-8", errors="surrogatepass"))
    if monotonic() >= deadline:
        return timed_out
    if "schema_error" in response:
        raise SchemaError(response["schema_error"])
    return SearchResult(**response)


def _brute_force(problem_json: str) -> SearchResult:
    problem = load_problem(problem_json)
    variable_count = sum(len(employee.availability) for employee in problem.employees.values())
    if variable_count > MAX_VARIABLES:
        return SearchResult("UNKNOWN", stop_reason="candidate_limit")
    variables = sorted(
        (day, shift_id, employee_id)
        for employee_id, employee in problem.employees.items()
        for day, shift_id in employee.availability
    )

    best: list[Assignment] | None = None
    best_cost: int | None = None
    for chosen in product((False, True), repeat=variable_count):
        rows = [
            Assignment(employee_id=employee_id, day=day, shift_id=shift_id)
            for (day, shift_id, employee_id), include in zip(variables, chosen)
            if include
        ]
        observed = check_assignment(problem_json, rows)
        if not observed.violations and (best_cost is None or observed.objective < best_cost):
            best, best_cost = rows, observed.objective

    candidate_count = 2 ** variable_count
    if best is None:
        return SearchResult("INFEASIBLE", candidates_checked=candidate_count)
    return SearchResult("OPTIMAL", best, best_cost, candidate_count)


def _greedy(problem_json: str) -> SearchResult:
    problem = load_problem(problem_json)
    rows: list[Assignment] = []
    used_days: set[tuple[str, str]] = set()
    remaining = {key: employee.max_minutes for key, employee in problem.employees.items()}

    for slot, required in sorted(problem.demand.items()):
        if required == 0:
            continue
        day, shift_id = slot
        minutes = problem.shift_minutes[shift_id]
        eligible = sorted(
            (employee.day_off.get(day, 0), employee_id)
            for employee_id, employee in problem.employees.items()
            if slot in employee.availability
            and (employee_id, day) not in used_days
            and remaining[employee_id] >= minutes
        )
        if len(eligible) < required:
            return SearchResult("SEARCH_FAILED", stop_reason="unfilled_slot")
        for _, employee_id in eligible[:required]:
            rows.append(Assignment(employee_id=employee_id, day=day, shift_id=shift_id))
            used_days.add((employee_id, day))
            remaining[employee_id] -= minutes

    observed = check_assignment(problem_json, rows)
    if observed.violations:
        return SearchResult("SEARCH_FAILED", candidates_checked=1, stop_reason="checker_rejected")
    return SearchResult("FEASIBLE", rows, observed.objective, candidates_checked=1)


def _worker(method: str) -> None:
    problem_json = sys.stdin.buffer.read().decode("utf-8", errors="surrogatepass")
    search = {"brute_force": _brute_force, "greedy": _greedy}[method]
    try:
        response = asdict(search(problem_json))
    except SchemaError as exc:
        response = {"schema_error": str(exc)}
    # Preserve the exact code points of IDs accepted by the original input parser.
    output = json.dumps(response, ensure_ascii=False)
    sys.stdout.buffer.write(output.encode("utf-8", errors="surrogatepass"))


if __name__ == "__main__":
    _worker(sys.argv[1])
