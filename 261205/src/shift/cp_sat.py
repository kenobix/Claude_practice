"""Solve the shift problem with CP-SAT and independently check the result."""

import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired
from time import monotonic
from typing import TYPE_CHECKING, Literal

from .baselines import MAX_TIME_SECONDS, Assignment
from .checker import check_assignment
from .schema import MAX_INT, Problem, SchemaError, load_problem

if TYPE_CHECKING:
    from ortools.sat.python import cp_model

# v9.15 model validation limits the unconstrained activity of an integer expression.
MAX_ACTIVITY = MAX_INT // 2
RANDOM_SEED = 1
NUM_WORKERS = 1

Status = Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN", "MODEL_INVALID"]


class SolverUnavailable(RuntimeError):
    """The OR-Tools runtime could not be imported."""


class _CpSatRangeError(ValueError):
    """An integer expression exceeds the backend activity limit."""


@dataclass(frozen=True)
class CpSatResult:
    status: Status
    assignments: list[Assignment] | None = None
    objective: int | None = None
    lower_bound: int | None = None
    elapsed_seconds: float = 0.0
    stop_reason: str | None = None
    detail: str | None = None


def solve_cp_sat(
    problem_json: str, *, time_limit_seconds: float = MAX_TIME_SECONDS
) -> CpSatResult:
    """Validate, solve and check within a supervised wall-clock budget."""
    if type(time_limit_seconds) not in (int, float) or not 0 <= time_limit_seconds <= MAX_TIME_SECONDS:
        raise ValueError(f"time_limit_seconds must be between 0 and {MAX_TIME_SECONDS:g}")
    if not isinstance(problem_json, str):
        raise SchemaError("problem: expected JSON text")

    start = monotonic()
    deadline = start + time_limit_seconds
    timed_out = CpSatResult("UNKNOWN", stop_reason="external_time_limit")
    result = timed_out
    if time_limit_seconds:
        result = _run_worker(problem_json, deadline, timed_out)
    end = monotonic()
    if end >= deadline:
        result = timed_out
    return replace(result, elapsed_seconds=end - start)


def _run_worker(problem_json: str, deadline: float, timed_out: CpSatResult) -> CpSatResult:
    raw = problem_json.encode("utf-8", errors="surrogatepass")
    if monotonic() >= deadline:
        return timed_out

    command = [sys.executable, "-E", "-s", "-B", "-m", "shift.cp_sat", str(deadline)]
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
        raise RuntimeError(f"CP-SAT worker exited with status {worker.returncode}")
    response = json.loads(output.decode("utf-8", errors="surrogatepass"))
    if monotonic() >= deadline:
        return timed_out
    if "schema_error" in response:
        raise SchemaError(response["schema_error"])
    if "solver_unavailable" in response:
        raise SolverUnavailable(response["solver_unavailable"])
    return CpSatResult(**response)


def _build_model(
    problem: Problem, model: "cp_model.CpModel"
) -> tuple[dict[tuple[str, str, str], "cp_model.IntVar"], "cp_model.LinearExprT"]:
    variables: dict[tuple[str, str, str], cp_model.IntVar] = {}
    # A direct contradiction needs no workload or objective expressions.
    supply = Counter(
        slot for employee in problem.employees.values() for slot in employee.availability
    )
    if any(required > supply[slot] for slot, required in problem.demand.items()):
        model.add_bool_or([])
        return variables, 0

    by_slot: dict[tuple[str, str], list[cp_model.IntVar]] = defaultdict(list)
    objective_terms: list[tuple[int, cp_model.IntVar]] = []

    for employee_id, employee in sorted(problem.employees.items()):
        by_day: dict[str, list[cp_model.IntVar]] = defaultdict(list)
        workload_terms: list[tuple[int, cp_model.IntVar]] = []
        for day, shift_id in sorted(employee.availability):
            # Unavailable variables are fixed at zero by omission.
            var = model.new_bool_var(f"x{len(variables)}")
            variables[employee_id, day, shift_id] = var
            by_slot[day, shift_id].append(var)
            by_day[day].append(var)
            minutes = problem.shift_minutes[shift_id]
            weight = employee.day_off.get(day, 0)
            if minutes:
                workload_terms.append((minutes, var))
            if weight:
                objective_terms.append((weight, var))

        for daily_variables in by_day.values():
            model.add_at_most_one(daily_variables)
        # Omitting a redundant constraint also avoids encoding an oversized RHS.
        workload_max = sum(minutes for minutes, _ in workload_terms)
        if employee.max_minutes < workload_max:
            if workload_max > MAX_ACTIVITY:
                raise _CpSatRangeError(
                    f"workload activity for {employee_id!r} exceeds {MAX_ACTIVITY}"
                )
            workload = sum(minutes * var for minutes, var in workload_terms)
            model.add(workload <= employee.max_minutes)

    for slot, required in sorted(problem.demand.items()):
        model.add(sum(by_slot[slot]) == required)

    if sum(weight for weight, _ in objective_terms) > MAX_ACTIVITY:
        raise _CpSatRangeError(f"objective activity exceeds {MAX_ACTIVITY}")
    objective = sum(weight * var for weight, var in objective_terms)
    model.minimize(objective)
    return variables, objective


def _solve(problem_json: str, deadline: float) -> CpSatResult:
    problem = load_problem(problem_json)
    if monotonic() >= deadline:
        return CpSatResult("UNKNOWN", stop_reason="external_time_limit")
    try:
        from ortools.sat.python import cp_model
    except ImportError as exc:
        raise SolverUnavailable(str(exc)) from exc

    model = cp_model.CpModel()
    try:
        variables, objective = _build_model(problem, model)
    except _CpSatRangeError as exc:
        return CpSatResult("MODEL_INVALID", stop_reason="cp_sat_integer_range", detail=str(exc))
    invalid = model.validate()
    if invalid:
        return CpSatResult("MODEL_INVALID", stop_reason="model_validation", detail=invalid)

    remaining = deadline - monotonic()
    if remaining <= 0:
        return CpSatResult("UNKNOWN", stop_reason="external_time_limit")
    solver = cp_model.CpSolver()
    solver.parameters.random_seed = RANDOM_SEED
    solver.parameters.num_workers = NUM_WORKERS
    # Keep time for extraction, independent checking and transport back to the parent.
    solver.parameters.max_time_in_seconds = remaining * 0.9
    # Gap checks use doubles. Disabling both prevents rounding from proving OPTIMAL.
    solver.parameters.absolute_gap_limit = 0
    solver.parameters.relative_gap_limit = 0

    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        return CpSatResult("INFEASIBLE")
    if status == cp_model.UNKNOWN:
        return CpSatResult("UNKNOWN", stop_reason="solver_incomplete")
    if status == cp_model.MODEL_INVALID:
        return CpSatResult(
            "MODEL_INVALID", stop_reason="solver_model_invalid", detail=solver.solution_info()
        )
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"unexpected CP-SAT status {status!r}")

    rows = [
        Assignment(employee_id=employee_id, day=day, shift_id=shift_id)
        for (employee_id, day, shift_id), var in variables.items()
        if solver.boolean_value(var)
    ]
    observed = check_assignment(problem_json, rows)
    if observed.violations:
        return CpSatResult("MODEL_INVALID", stop_reason="checker_rejected")
    if observed.objective != solver.value(objective):
        return CpSatResult("MODEL_INVALID", stop_reason="objective_mismatch")

    if status == cp_model.OPTIMAL:
        return CpSatResult("OPTIMAL", rows, observed.objective, lower_bound=observed.objective)
    # The native best bound is a double. Do not publish it as an exact lower bound.
    return CpSatResult("FEASIBLE", rows, observed.objective, stop_reason="solver_incomplete")


def _worker(deadline: float) -> None:
    problem_json = sys.stdin.buffer.read().decode("utf-8", errors="surrogatepass")
    try:
        response = asdict(_solve(problem_json, deadline))
    except SchemaError as exc:
        response = {"schema_error": str(exc)}
    except SolverUnavailable as exc:
        response = {"solver_unavailable": str(exc)}
    # Preserve exact ID code points through the internal JSON pipe.
    output = json.dumps(response, ensure_ascii=False)
    sys.stdout.buffer.write(output.encode("utf-8", errors="surrogatepass"))


if __name__ == "__main__":
    _worker(float(sys.argv[1]))
