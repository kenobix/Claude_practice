"""Check candidate assignments against original problem JSON."""

from collections import Counter
from dataclasses import dataclass
from typing import NamedTuple

from .schema import load_problem


@dataclass(frozen=True)
class Violation:
    code: str
    employee_id: str | None = None
    day: str | None = None
    shift_id: str | None = None
    row: int | None = None
    actual: int | None = None
    required: int | None = None


class CheckResult(NamedTuple):
    violations: tuple[Violation, ...]
    objective: int


def check_assignment(problem_json: str, assignments: object) -> CheckResult:
    """Recompute violations and objective from JSON and a decoded assignment list."""
    problem = load_problem(problem_json)
    if not isinstance(assignments, list):
        return CheckResult((Violation("invalid_assignment_list"),), 0)

    violations: list[Violation] = []
    assigned = set()
    coverage = Counter()
    daily = Counter()
    worked_minutes = Counter()
    objective = 0

    for index, row in enumerate(assignments):
        if (
            not isinstance(row, dict)
            or row.keys() != {"employee_id", "day", "shift_id"}
            or any(not isinstance(value, str) or not value.strip() for value in row.values())
        ):
            violations.append(Violation("invalid_assignment", row=index))
            continue

        employee_id, day, shift_id = row["employee_id"], row["day"], row["shift_id"]
        location = (employee_id, day, shift_id)
        unknown = []
        if employee_id not in problem.employees:
            unknown.append("unknown_employee")
        if day not in problem.days:
            unknown.append("unknown_day")
        if shift_id not in problem.shift_minutes:
            unknown.append("unknown_shift")
        if unknown:
            violations.extend(Violation(code, *location, row=index) for code in unknown)
            continue

        slot = (day, shift_id)
        if slot not in problem.demand:
            violations.append(Violation("undeclared_slot", *location, row=index))
            continue
        if location in assigned:
            violations.append(Violation("duplicate_assignment", *location, row=index))
            continue

        employee = problem.employees[employee_id]
        assigned.add(location)
        if slot not in employee.availability:
            violations.append(Violation("unavailable", *location, row=index))
        coverage[slot] += 1
        daily[employee_id, day] += 1
        worked_minutes[employee_id] += problem.shift_minutes[shift_id]
        objective += employee.day_off.get(day, 0)

    for (day, shift_id), required in sorted(problem.demand.items()):
        actual = coverage[day, shift_id]
        if actual != required:
            code = "understaffed" if actual < required else "overstaffed"
            violations.append(Violation(code, day=day, shift_id=shift_id,
                                        actual=actual, required=required))

    for (employee_id, day), actual in sorted(daily.items()):
        if actual > 1:
            violations.append(Violation("multiple_shifts_per_day", employee_id, day,
                                        actual=actual, required=1))

    for employee_id, actual in sorted(worked_minutes.items()):
        limit = problem.employees[employee_id].max_minutes
        if actual > limit:
            violations.append(Violation("max_minutes_exceeded", employee_id,
                                        actual=actual, required=limit))

    return CheckResult(tuple(violations), objective)
