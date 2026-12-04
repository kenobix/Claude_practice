"""Read and validate version 1 of the shift problem JSON format."""

import json
from collections import Counter
from dataclasses import dataclass

MAX_INT = (1 << 63) - 1
Slot = tuple[str, str]


class SchemaError(ValueError):
    """The problem JSON does not conform to the input schema."""


@dataclass(frozen=True)
class Employee:
    max_minutes: int
    availability: frozenset[Slot]
    day_off: dict[str, int]


@dataclass(frozen=True)
class Problem:
    schema_version: int
    days: frozenset[str]
    shift_minutes: dict[str, int]
    demand: dict[Slot, int]
    employees: dict[str, Employee]


def _unique_members(pairs: list[tuple[str, object]]) -> dict[str, object]:
    members = {}
    for key, value in pairs:
        if key in members:
            raise SchemaError(f"duplicate JSON member: {key!r}")
        members[key] = value
    return members


def _reject_constant(token: str) -> None:
    raise SchemaError(f"invalid JSON constant: {token}")


def _record(value: object, fields: str, path: str) -> dict:
    keys = set(fields.split())
    if not isinstance(value, dict) or value.keys() != keys:
        raise SchemaError(f"{path}: expected object with fields {', '.join(sorted(keys))}")
    return value


def _array(value: object, path: str) -> list:
    if not isinstance(value, list):
        raise SchemaError(f"{path}: expected array")
    return value


def _identifier(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{path}: expected nonblank string ID")
    return value


def _integer(value: object, path: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT:
        raise SchemaError(f"{path}: expected integer in [0, {MAX_INT}]")
    return value


def _add_unique(mapping: dict, key, value, path: str) -> None:
    if key in mapping:
        raise SchemaError(f"{path}: duplicate ID or reference {key!r}")
    mapping[key] = value


def _slot(row: dict, days: frozenset[str], shifts: dict[str, int], path: str) -> Slot:
    day = _identifier(row["day"], f"{path}.day")
    shift = _identifier(row["shift_id"], f"{path}.shift_id")
    if day not in days:
        raise SchemaError(f"{path}.day: unknown day {day!r}")
    if shift not in shifts:
        raise SchemaError(f"{path}.shift_id: unknown shift {shift!r}")
    return day, shift


def _employee(
    value: object,
    days: frozenset[str],
    shift_minutes: dict[str, int],
    demand: dict[Slot, int],
    path: str,
) -> tuple[str, Employee]:
    row = _record(value, "id max_minutes availability day_off", path)
    employee_id = _identifier(row["id"], f"{path}.id")
    max_minutes = _integer(row["max_minutes"], f"{path}.max_minutes")

    availability: set[Slot] = set()
    for i, item in enumerate(_array(row["availability"], f"{path}.availability")):
        item_path = f"{path}.availability[{i}]"
        reference = _record(item, "day shift_id", item_path)
        slot = _slot(reference, days, shift_minutes, item_path)
        if slot not in demand:
            raise SchemaError(f"{item_path}: undeclared slot {slot!r}")
        if slot in availability:
            raise SchemaError(f"{item_path}: duplicate availability {slot!r}")
        availability.add(slot)

    day_off: dict[str, int] = {}
    for i, item in enumerate(_array(row["day_off"], f"{path}.day_off")):
        item_path = f"{path}.day_off[{i}]"
        preference = _record(item, "day weight", item_path)
        day = _identifier(preference["day"], f"{item_path}.day")
        if day not in days:
            raise SchemaError(f"{item_path}.day: unknown day {day!r}")
        weight = _integer(preference["weight"], f"{item_path}.weight")
        _add_unique(day_off, day, weight, item_path)
    return employee_id, Employee(max_minutes, frozenset(availability), day_off)


def load_problem(problem_json: str) -> Problem:
    """Validate the original JSON text, including duplicate object members."""
    if not isinstance(problem_json, str):
        raise SchemaError("problem: expected JSON text")
    try:
        payload = json.loads(
            problem_json, object_pairs_hook=_unique_members, parse_constant=_reject_constant
        )
    except SchemaError:
        raise
    except (ValueError, RecursionError) as exc:
        raise SchemaError(f"problem: invalid JSON: {exc}") from exc

    data = _record(payload, "schema_version days shifts slots employees", "problem")
    version = _integer(data["schema_version"], "schema_version")
    if version != 1:
        raise SchemaError(f"schema_version: unsupported version {version}")

    days = frozenset(
        _identifier(day, f"days[{i}]") for i, day in enumerate(_array(data["days"], "days"))
    )
    if len(days) != len(data["days"]):
        raise SchemaError("days: duplicate day ID")

    shift_minutes: dict[str, int] = {}
    for i, item in enumerate(_array(data["shifts"], "shifts")):
        path = f"shifts[{i}]"
        shift = _record(item, "id minutes", path)
        shift_id = _identifier(shift["id"], f"{path}.id")
        minutes = _integer(shift["minutes"], f"{path}.minutes")
        _add_unique(shift_minutes, shift_id, minutes, path)

    demand: dict[Slot, int] = {}
    for i, item in enumerate(_array(data["slots"], "slots")):
        path = f"slots[{i}]"
        row = _record(item, "day shift_id required", path)
        slot = _slot(row, days, shift_minutes, path)
        required = _integer(row["required"], f"{path}.required")
        _add_unique(demand, slot, required, path)

    employees: dict[str, Employee] = {}
    for i, item in enumerate(_array(data["employees"], "employees")):
        path = f"employees[{i}]"
        employee_id, employee = _employee(item, days, shift_minutes, demand, path)
        _add_unique(employees, employee_id, employee, path)

    # Bound the raw linear expressions even for assignments that fail constraints.
    if sum(shift_minutes[shift] for _, shift in demand) > MAX_INT:
        raise SchemaError("slots: workload expression exceeds signed 64-bit range")
    slots_per_day = Counter(day for day, _ in demand)
    objective_bound = sum(
        weight * slots_per_day[day]
        for employee in employees.values()
        for day, weight in employee.day_off.items()
    )
    if objective_bound > MAX_INT:
        raise SchemaError("employees: objective expression exceeds signed 64-bit range")
    return Problem(version, days, shift_minutes, demand, employees)
