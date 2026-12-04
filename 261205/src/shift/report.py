"""Verify solver results before publishing them."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from time import monotonic

from .baselines import MAX_TIME_SECONDS, Assignment, SearchResult, brute_force, greedy
from .checker import check_assignment
from .cp_sat import NUM_WORKERS, RANDOM_SEED, CpSatResult, solve_cp_sat
from .schema import load_problem


SOLVERS = {"cp-sat": solve_cp_sat, "brute-force": brute_force, "greedy": greedy}
SOLUTION_STATUSES = frozenset({"OPTIMAL", "FEASIBLE"})
UNSOLVED_STATUSES = frozenset({"INFEASIBLE", "UNKNOWN", "MODEL_INVALID", "SEARCH_FAILED"})


class ReportError(ValueError):
    """A solver result is inconsistent or failed independent verification."""


@dataclass(frozen=True)
class CheckedResult:
    status: str
    assignments: list[Assignment] | None
    objective: int | None
    lower_bound: int | None
    lower_bound_source: str | None
    relative_gap: float | None
    violation_count: int | None
    stop_reason: str | None
    detail: str | None


def _slot_lower_bound(problem_json: str) -> int:
    """Relax daily and workload limits, then pick the cheapest workers per slot."""
    problem = load_problem(problem_json)
    weights_by_slot = defaultdict(list)
    for employee in problem.employees.values():
        for day, shift in employee.availability:
            weights_by_slot[day, shift].append(employee.day_off.get(day, 0))
    return sum(
        sum(sorted(weights_by_slot[slot])[:required])
        for slot, required in problem.demand.items()
    )


def adapt_result(
    problem_json: str, result: CpSatResult | SearchResult, *, derive_bound: bool = False
) -> CheckedResult:
    """Publish a solution only after rechecking it against the original JSON."""
    status = result.status
    assignments = result.assignments
    stop_reason = result.stop_reason
    objective = result.objective
    bound = result.lower_bound if isinstance(result, CpSatResult) else None
    detail = result.detail if isinstance(result, CpSatResult) else None

    if stop_reason in {"checker_rejected", "objective_mismatch"}:
        raise ReportError(f"solver-side verification rejected the solution: {stop_reason}")
    if stop_reason in {"external_time_limit", "time_limit", "candidate_limit"} and status != "UNKNOWN":
        raise ReportError("an external stop cannot carry a conclusive status or a solution")
    if stop_reason == "solver_incomplete" and status not in {"UNKNOWN", "FEASIBLE"}:
        raise ReportError("an incomplete solve cannot carry a conclusive status")
    if status in UNSOLVED_STATUSES:
        if assignments is not None or objective is not None or bound is not None:
            raise ReportError(f"{status} carried solution data")
        return CheckedResult(
            status, None, None, None, None, None, None, stop_reason, detail
        )

    if status not in SOLUTION_STATUSES:
        raise ReportError(f"unrecognized solver status: {status!r}")
    observed = check_assignment(problem_json, assignments)
    if observed.violations:
        codes = ", ".join(sorted({violation.code for violation in observed.violations}))
        raise ReportError(f"independent checker rejected the solution: {codes}")
    if type(objective) is not int or objective != observed.objective:
        raise ReportError("solver objective differs from the checked integer objective")
    if bound is not None and (type(bound) is not int or not 0 <= bound <= objective):
        raise ReportError("lower bound must be a nonnegative integer no greater than the objective")
    bound_source = None
    if status == "OPTIMAL":
        if bound is not None and bound != objective:
            raise ReportError("optimal result carried a different lower bound")
        bound = objective
        bound_source = "optimality"
    else:
        if bound is not None:
            raise ReportError("unverified lower bound on a feasible result")
        if derive_bound:
            bound = _slot_lower_bound(problem_json)
            if bound > objective:
                raise ReportError("slot relaxation exceeds the verified objective")
            bound_source = "slot_relaxation"
    # Subtract integers before converting the ratio to a float for JSON.
    gap = (objective - bound) / max(1, abs(objective)) if bound is not None else None
    # Detach the published payload from mutable solver-owned rows.
    checked_assignments = [row.copy() for row in assignments]
    return CheckedResult(
        status, checked_assignments, objective, bound, bound_source, gap, 0, stop_reason, detail
    )


def run_solver(
    problem_json: str, solver: str, *, time_limit_seconds: float = MAX_TIME_SECONDS
) -> dict:
    """Use a common timing boundary for all solver entry points."""
    solve = SOLVERS[solver]
    start = monotonic()
    raw_result = solve(problem_json, time_limit_seconds=time_limit_seconds)
    solved = monotonic()
    checked = adapt_result(problem_json, raw_result, derive_bound=True)
    verified = monotonic()
    return {
        **asdict(checked),
        "elapsed_seconds": solved - start,
        "verification_seconds": verified - solved if checked.assignments is not None else None,
        "settings": {
            "solver": solver,
            "random_seed": RANDOM_SEED if solver == "cp-sat" else None,
            "num_workers": NUM_WORKERS if solver == "cp-sat" else 1,
            "time_limit_seconds": time_limit_seconds,
        },
    }
