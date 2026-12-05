import json
from itertools import product
from pathlib import Path

import pytest

from shift.checker import CheckResult, Violation, check_assignment
from shift.schema import SchemaError, load_problem

TINY = (Path(__file__).parents[1] / "fixtures" / "tiny.json").read_text(encoding="utf-8")
I64_LIMIT = 9_223_372_036_854_775_807


def assignment(employee_id, day="D1", shift_id="early"):
    return {"employee_id": employee_id, "day": day, "shift_id": shift_id}


def slot(day, shift_id):
    return {"day": day, "shift_id": shift_id}


def add_late(problem):
    problem["shifts"].append({"id": "late", "minutes": 120})
    problem["slots"].append({**slot("D1", "late"), "required": 1})


def two_day_problem():
    problem = json.loads(TINY)
    add_late(problem)
    problem["days"].append("D2")
    problem["slots"].append({**slot("D2", "early"), "required": 1})
    a, b = problem["employees"]
    for employee, weights in ((a, [2, 3]), (b, [5, 7])):
        employee["max_minutes"] = 120
        employee["availability"].append(slot("D2", "early"))
        employee["day_off"] = [
            {"day": day, "weight": weight} for day, weight in zip(["D1", "D2"], weights)
        ]
    b["availability"].append(slot("D1", "late"))
    return problem


@pytest.mark.parametrize(("employee", "cost"), [("B", 0), ("A", 2)])
def test_tiny_hand_calculation(employee, cost):
    assert check_assignment(TINY, [assignment(employee)]) == CheckResult((), cost)


def test_multiple_equal_cost_assignments_are_allowed():
    problem = json.loads(TINY)
    problem["employees"][0]["day_off"] = []
    for employee in ("A", "B"):
        assert check_assignment(json.dumps(problem), [assignment(employee)]) == CheckResult((), 0)


def test_duplicate_does_not_increase_coverage_time_or_cost():
    result = check_assignment(TINY, [assignment("A"), assignment("A")])
    assert result == CheckResult((Violation("duplicate_assignment", "A", "D1", "early", row=1),), 2)


def test_two_distinct_shifts_in_one_day_are_detected_at_exact_time_limit():
    problem = json.loads(TINY)
    add_late(problem)
    a = problem["employees"][0]
    a["availability"].append(slot("D1", "late"))
    a["max_minutes"] = 180
    result = check_assignment(json.dumps(problem), [assignment("A"), assignment("A", shift_id="late")])
    violation = Violation("multiple_shifts_per_day", "A", "D1", actual=2, required=1)
    assert result == CheckResult((violation,), 4)


@pytest.mark.parametrize(
    ("rows", "code", "actual", "cost"),
    [([], "understaffed", 0, 0), ([assignment("A"), assignment("B")], "overstaffed", 2, 2)],
)
def test_staffing_must_equal_demand(rows, code, actual, cost):
    violation = Violation(code, day="D1", shift_id="early", actual=actual, required=1)
    assert check_assignment(TINY, rows) == CheckResult((violation,), cost)


def test_unavailable_assignment_is_reported_even_if_it_fills_the_slot():
    problem = json.loads(TINY)
    problem["employees"][0]["availability"] = []
    result = check_assignment(json.dumps(problem), [assignment("A")])
    assert result == CheckResult((Violation("unavailable", "A", "D1", "early", row=0),), 2)


@pytest.mark.parametrize("limit", [119, 120, 121])
def test_minutes_sum_across_days_at_boundary(limit):
    problem = two_day_problem()
    problem["employees"][0]["max_minutes"] = limit
    rows = [assignment("A"), assignment("B", shift_id="late"), assignment("A", "D2")]
    violations = (Violation("max_minutes_exceeded", "A", actual=120, required=119),) if limit == 119 else ()
    assert check_assignment(json.dumps(problem), rows) == CheckResult(violations, 10)


@pytest.mark.parametrize(
    ("row", "codes"),
    [
        (assignment("Z"), ["unknown_employee"]),
        (assignment("A", "D3"), ["unknown_day"]),
        (assignment("A", shift_id="night"), ["unknown_shift"]),
        (assignment("Z", "D3", "night"), ["unknown_employee", "unknown_day", "unknown_shift"]),
    ],
)
def test_unknown_assignment_references_do_not_fill_or_score(row, codes):
    result = check_assignment(TINY, [row])
    assert [v.code for v in result.violations] == [*codes, "understaffed"]
    assert result.objective == 0


def test_known_day_and_shift_can_form_an_undeclared_slot():
    result = check_assignment(json.dumps(two_day_problem()), [assignment("B", "D2", "late")])
    assert result.violations[0] == Violation("undeclared_slot", "B", "D2", "late", row=0)
    assert [v.code for v in result.violations[1:]] == ["understaffed"] * 3
    assert result.objective == 0


@pytest.mark.parametrize("row", [[], {}, {**assignment("A"), "objective": 0}, assignment(1), assignment(" ")])
def test_invalid_assignment_rows_do_not_fill_or_score(row):
    result = check_assignment(TINY, [row])
    assert result.violations[0] == Violation("invalid_assignment", row=0)
    assert [v.code for v in result.violations] == ["invalid_assignment", "understaffed"]
    assert result.objective == 0


def test_nonlist_assignment_is_invalid():
    assert check_assignment(TINY, {"objective": 0}) == CheckResult(
        (Violation("invalid_assignment_list"),), 0
    )


def test_zero_demand_and_zero_minute_shifts():
    problem = json.loads(TINY)
    problem["slots"][0]["required"] = 0
    problem["shifts"][0]["minutes"] = 0
    problem["employees"][0]["max_minutes"] = 0
    source = json.dumps(problem)
    assert check_assignment(source, []) == CheckResult((), 0)
    over = Violation("overstaffed", day="D1", shift_id="early", actual=1, required=0)
    assert check_assignment(source, [assignment("A")]) == CheckResult((over,), 2)
    problem["slots"][0]["required"] = 1
    assert check_assignment(json.dumps(problem), [assignment("A")]) == CheckResult((), 2)


def test_empty_problem_is_trivially_feasible():
    source = '{"schema_version":1,"days":[],"shifts":[],"slots":[],"employees":[]}'
    assert check_assignment(source, []) == CheckResult((), 0)


@pytest.mark.parametrize(
    ("path", "value", "error"),
    [
        (("schema_version",), 2, "unsupported version"),
        (("schema_version",), True, "expected integer"),
        (("schema_version",), "1", "expected integer"),
        (("days",), {"D1": True}, "expected array"),
        (("days",), ["D1", "D1"], "duplicate day"),
        (("days", 0), "", "nonblank string ID"),
        (("shifts", 0, "id"), 1, "nonblank string ID"),
        (("slots", 0, "day"), "D9", "unknown day"),
        (("slots", 0, "shift_id"), "night", "unknown shift"),
        (("slots", 0, "required"), -1, "expected integer"),
        (("slots", 0, "required"), 1.0, "expected integer"),
        (("slots", 0, "required"), I64_LIMIT + 1, "expected integer"),
        (("shifts", 0, "minutes"), -1, "expected integer"),
        (("shifts", 0, "minutes"), False, "expected integer"),
        (("employees", 0, "max_minutes"), -1, "expected integer"),
        (("employees", 0, "max_minutes"), None, "expected integer"),
        (("employees", 0, "day_off", 0, "weight"), -1, "expected integer"),
        (("employees", 0, "day_off", 0, "weight"), "2", "expected integer"),
        (("employees", 0, "day_off", 0, "day"), "D9", "unknown day"),
        (("employees", 0, "availability", 0, "day"), "D9", "unknown day"),
        (("employees", 0, "availability", 0, "shift_id"), "night", "unknown shift"),
        (("employees", 0, "availability", 0), {"day": "D1"}, "expected object"),
        (("employees", 0, "availability", 0), {**slot("D1", "early"), "minutes": 60}, "expected object"),
    ],
)
def test_invalid_fields(path, value, error):
    problem = json.loads(TINY)
    field = problem
    for key in path[:-1]:
        field = field[key]
    field[path[-1]] = value
    with pytest.raises(SchemaError, match=error):
        check_assignment(json.dumps(problem), [])


@pytest.mark.parametrize(
    ("path", "error"),
    [
        (("shifts",), "duplicate ID"),
        (("slots",), "duplicate ID"),
        (("employees",), "duplicate ID"),
        (("employees", 0, "availability"), "duplicate availability"),
        (("employees", 0, "day_off"), "duplicate ID"),
    ],
)
def test_duplicate_ids_and_references(path, error):
    problem = json.loads(TINY)
    records = problem
    for key in path:
        records = records[key]
    records.append(records[0])
    with pytest.raises(SchemaError, match=error):
        load_problem(json.dumps(problem))


def test_availability_must_name_a_declared_slot():
    problem = two_day_problem()
    problem["employees"][0]["availability"].append(slot("D2", "late"))
    with pytest.raises(SchemaError, match="undeclared slot"):
        load_problem(json.dumps(problem))


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        ('{"schema_version": 1, "schema_version": 1}', "duplicate JSON member"),
        ('{"rows": [{"id": "A", "id": "B"}]}', "duplicate JSON member"),
        ('{"n": NaN}', "invalid JSON constant"),
        ('{"n": Infinity}', "invalid JSON constant"),
        ('{"n": -Infinity}', "invalid JSON constant"),
        ('{"schema_version":1,}', "invalid JSON"),
        ('{"schema_version": ' + "9" * 5000 + ', "days":[], "shifts":[], "slots":[], "employees":[]}',
         "invalid JSON|expected integer"),
        ([], "expected JSON text"),
        ("[]", "expected object"),
    ],
)
def test_invalid_json(raw, error):
    with pytest.raises(SchemaError, match=error):
        load_problem(raw)


@pytest.mark.parametrize("bound", [I64_LIMIT - 1, I64_LIMIT, I64_LIMIT + 1])
def test_raw_workload_sum_boundary(bound):
    problem = json.loads(TINY)
    add_late(problem)
    for shift, minutes in zip(problem["shifts"], [I64_LIMIT - 1, bound - (I64_LIMIT - 1)]):
        shift["minutes"] = minutes
    a, b = problem["employees"]
    a["max_minutes"] = I64_LIMIT
    b["availability"].append(slot("D1", "late"))
    b["max_minutes"] = I64_LIMIT
    source = json.dumps(problem)
    if bound > I64_LIMIT:
        with pytest.raises(SchemaError, match="workload expression"):
            load_problem(source)
    else:
        assert check_assignment(source, [assignment("A"), assignment("B", shift_id="late")]) == (
            CheckResult((), 2)
        )


@pytest.mark.parametrize("bound", [I64_LIMIT - 1, I64_LIMIT, I64_LIMIT + 1])
def test_objective_product_and_sum_boundary(bound):
    problem = json.loads(TINY)
    add_late(problem)
    half = (I64_LIMIT - 1) // 2
    a, b = problem["employees"]
    a["day_off"][0]["weight"] = half
    b["day_off"][0]["weight"] = 0
    a["availability"].append(slot("D1", "late"))
    a["max_minutes"] = 180
    problem["days"].append("D2")
    problem["slots"].append({**slot("D2", "early"), "required": 1})
    b["availability"].append(slot("D2", "early"))
    b["day_off"].append({"day": "D2", "weight": bound - 2 * half})
    source = json.dumps(problem)
    if bound > I64_LIMIT:
        with pytest.raises(SchemaError, match="objective expression"):
            load_problem(source)
    else:
        rows = [assignment("A"), assignment("A", shift_id="late"), assignment("B", "D2")]
        result = check_assignment(source, rows)
        assert result.objective == bound
        assert [v.code for v in result.violations] == ["multiple_shifts_per_day"]


def test_individual_demand_and_weight_can_reach_signed_maximum():
    problem = json.loads(TINY)
    problem["slots"][0]["required"] = I64_LIMIT
    problem["employees"][0]["day_off"][0]["weight"] = I64_LIMIT
    result = check_assignment(json.dumps(problem), [assignment("A")])
    shortage = Violation("understaffed", day="D1", shift_id="early", actual=1, required=I64_LIMIT)
    assert result == CheckResult((shortage,), I64_LIMIT)


def reverse_json(value):
    if isinstance(value, dict):
        return {key: reverse_json(item) for key, item in reversed(list(value.items()))}
    if isinstance(value, list):
        return [reverse_json(item) for item in reversed(value)]
    return value


def test_exhaustive_small_case_matches_direct_arithmetic_under_permutation():
    problem = two_day_problem()
    source, reordered = json.dumps(problem), json.dumps(reverse_json(problem))
    assert load_problem(source) == load_problem(reordered)
    candidates = [
        assignment(staff, day, shift)
        for staff in ("A", "B")
        for day, shift in [("D1", "early"), ("D1", "late"), ("D2", "early")]
    ]

    feasible = []
    # These equations are for the fixed two-day problem only.
    for bits in product((0, 1), repeat=6):
        a1, a2, a3, b1, b2, b3 = bits
        expected = expected_violation_codes(
            (a1 + b1, a2 + b2, a3 + b3),
            (a1 + a2, b1 + b2),
            (60 * a1 + 120 * a2 + 60 * a3, 60 * b1 + 120 * b2 + 60 * b3),
            a2,
        )
        objective = 2 * (a1 + a2) + 3 * a3 + 5 * (b1 + b2) + 7 * b3
        rows = [row for row, bit in zip(candidates, bits) if bit]
        for raw in (source, reordered):
            observed = check_assignment(raw, rows)
            counts = sorted(v.code for v in observed.violations)
            assert counts == expected, bits
            assert observed.objective == objective, bits
        if not expected:
            feasible.append((bits, objective))

    assert feasible == [((1, 0, 1, 0, 1, 0), 10)]


def expected_violation_codes(coverage, per_day, minutes, unavailable):
    """Count expected diagnostics for the fixed case using its direct equations."""
    codes = (
        ["understaffed"] * coverage.count(0)
        + ["overstaffed"] * coverage.count(2)
        + ["multiple_shifts_per_day"] * per_day.count(2)
        + ["max_minutes_exceeded"] * sum(total > 120 for total in minutes)
        + ["unavailable"] * unavailable
    )
    return sorted(codes)
