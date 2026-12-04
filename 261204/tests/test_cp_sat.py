"""O3 acceptance tests for the real CP-SAT model and its result boundary."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from shift import cp_sat
from shift.baselines import brute_force, greedy
from shift.checker import CheckResult, Violation, check_assignment
from shift.schema import MAX_INT, SchemaError, load_problem

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SRC = FIXTURES.parent / "src"


def fixture(name):
    return (FIXTURES / f"{name}.json").read_text(encoding="utf-8")


def check_solution(raw, result, expected_objective):
    assert result.assignments is not None
    observed = check_assignment(raw, result.assignments)
    assert not observed.violations
    assert type(observed.objective) is type(result.objective) is int
    assert result.objective == observed.objective == expected_objective


def assert_no_solution(result):
    assert result.assignments is result.objective is result.lower_bound is None


@pytest.mark.parametrize("name", ["tiny", "greedy_trap", "all_unavailable"])
def test_fixed_examples_match_exhaustive_search(name):
    raw = fixture(name)
    expected = brute_force(raw)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == expected.status
    if name == "all_unavailable":
        assert result.status == "INFEASIBLE"
        assert_no_solution(result)
    else:
        assert result.status == "OPTIMAL"
        check_solution(raw, result, 0)
        assert result.objective == expected.objective == result.lower_bound
    if name == "greedy_trap":
        assert greedy(raw).status == "SEARCH_FAILED"


@pytest.mark.parametrize("required", [0, 3, MAX_INT])
def test_coverage_boundaries(required):
    problem = json.loads(fixture("tiny"))
    problem["slots"][0]["required"] = required
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    if required == 0:
        assert result.status == "OPTIMAL"
        check_solution(raw, result, 0)
        assert result.assignments == []
    else:
        assert result.status == "INFEASIBLE"
        assert_no_solution(result)


def test_supply_shortfall_proves_infeasibility_even_with_large_other_expressions():
    problem = json.loads(fixture("tiny"))
    problem["slots"][0]["required"] = 3
    problem["shifts"][0]["minutes"] = MAX_INT
    problem["employees"][0]["day_off"][0]["weight"] = MAX_INT
    raw = json.dumps(problem)
    expected = brute_force(raw)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == expected.status == "INFEASIBLE"
    assert_no_solution(result)


def test_empty_problem():
    raw = '{"schema_version":1,"days":[],"shifts":[],"slots":[],"employees":[]}'
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, 0)
    assert result.assignments == []


def reverse_order(value):
    if isinstance(value, list):
        return [reverse_order(item) for item in reversed(value)]
    if isinstance(value, dict):
        return {key: reverse_order(item) for key, item in reversed(value.items())}
    return value


def test_orders_and_tied_optima():
    tied = json.loads(fixture("greedy_trap"))
    tied["employees"][1]["availability"] = [
        {"day": slot["day"], "shift_id": slot["shift_id"]} for slot in tied["slots"]
    ]
    for order in (tied, reverse_order(tied)):
        raw = json.dumps(order)
        result = cp_sat.solve_cp_sat(raw)
        expected = brute_force(raw)
        assert result.status == expected.status == "OPTIMAL"
        check_solution(raw, result, 0)
        assert result.objective == expected.objective
        assert {row["employee_id"] for row in result.assignments} == {"A", "B"}


def test_daily_limit_excludes_cheaper_double_booking():
    problem = json.loads(fixture("greedy_trap"))
    problem["employees"][1]["day_off"] = [{"day": "D1", "weight": 7}]
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, 7)
    assert result.objective == brute_force(raw).objective


@pytest.mark.parametrize("minutes", [60, 2**53 + 1])
def test_period_workload_matters_across_days(minutes):
    second_slot = {"day": "D2", "shift_id": "early"}
    problem = json.loads(fixture("tiny"))
    problem["days"].append("D2")
    problem["shifts"][0]["minutes"] = minutes
    problem["slots"].append(dict(second_slot, required=1))
    for employee in problem["employees"]:
        employee["availability"].append(second_slot)
        employee["max_minutes"] = minutes
    problem["employees"][1]["day_off"] = [{"day": "D2", "weight": 7}]
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, 0)
    assert result.objective == brute_force(raw).objective

    # Losing one minute of capacity makes the second employee ineligible on both days.
    problem["employees"][1]["max_minutes"] -= 1
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "INFEASIBLE"
    assert_no_solution(result)


@pytest.mark.parametrize("expensive_first", [False, True])
def test_adjacent_objectives_above_exact_double_range(expensive_first):
    weights = [2**53 + 3, 2**53 + 4]
    if expensive_first:
        weights.reverse()
    problem = json.loads(fixture("tiny"))
    for employee, weight in zip(problem["employees"], weights):
        employee["day_off"] = [{"day": "D1", "weight": weight}]
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, min(weights))
    assert result.objective == brute_force(raw).objective == result.lower_bound


def test_objective_at_cp_sat_activity_limit():
    problem = json.loads(fixture("tiny"))
    problem["employees"] = problem["employees"][:1]
    problem["employees"][0]["day_off"][0]["weight"] = (2**63 - 1) // 2
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, (2**63 - 1) // 2)
    assert result.lower_bound == result.objective


@pytest.mark.parametrize("weight", [(2**63 - 1) // 2 + 1, MAX_INT])
def test_o0_valid_objective_can_exceed_cp_sat_range(weight):
    problem = json.loads(fixture("tiny"))
    problem["employees"][0]["day_off"][0]["weight"] = weight
    raw = json.dumps(problem)
    assert load_problem(raw)
    assert brute_force(raw).status == "OPTIMAL"
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "MODEL_INVALID"
    assert result.stop_reason == "cp_sat_integer_range"
    assert_no_solution(result)


def test_active_workload_above_cp_sat_range():
    problem = json.loads(fixture("tiny"))
    problem["shifts"][0]["minutes"] = MAX_INT
    for employee in problem["employees"]:
        employee["max_minutes"] = MAX_INT - 1
    raw = json.dumps(problem)
    assert load_problem(raw)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "MODEL_INVALID"
    assert result.stop_reason == "cp_sat_integer_range"
    assert_no_solution(result)


def test_unused_large_coefficients_and_nonbinding_max_minutes_are_safe():
    problem = json.loads(fixture("tiny"))
    problem["shifts"][0]["minutes"] = MAX_INT
    problem["employees"][0]["availability"] = []
    problem["employees"][0]["day_off"][0]["weight"] = MAX_INT
    problem["employees"][1]["max_minutes"] = MAX_INT
    raw = json.dumps(problem)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, 0)
    assert result.assignments[0]["employee_id"] == "B"


@pytest.mark.parametrize("malformed", ["{", '{"schema_version":1,"schema_version":1}', "[]"])
def test_rejects_invalid_before_importing_or_tools(monkeypatch, malformed):
    import builtins

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        assert name.split(".")[0] != "ortools"
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises(SchemaError):
        cp_sat._solve(malformed, time.monotonic() + 30)
    with pytest.raises(SchemaError):
        cp_sat.solve_cp_sat(malformed)


def test_native_parameters_use_one_worker_and_disable_gap_shortcuts(monkeypatch):
    from ortools.sat.python import cp_model

    solver = cp_model.CpSolver()
    monkeypatch.setattr(cp_model, "CpSolver", lambda: solver)
    result = cp_sat._solve(fixture("tiny"), time.monotonic() + 30)
    assert result.status == "OPTIMAL"
    assert solver.parameters.num_workers == solver.parameters.random_seed == 1
    assert solver.parameters.absolute_gap_limit == solver.parameters.relative_gap_limit == 0
    assert 0 < solver.parameters.max_time_in_seconds < 30


def test_checker_failure_withholds_native_solution(monkeypatch):
    monkeypatch.setattr(
        cp_sat, "check_assignment", lambda *_: CheckResult((Violation("understaffed"),), 0)
    )
    result = cp_sat._solve(fixture("tiny"), time.monotonic() + 30)
    assert result.status == "MODEL_INVALID"
    assert result.stop_reason == "checker_rejected"
    assert_no_solution(result)


def test_checker_integer_objective_mismatch_withholds_native_solution(monkeypatch):
    monkeypatch.setattr(cp_sat, "check_assignment", lambda *_: CheckResult((), 1))
    result = cp_sat._solve(fixture("tiny"), time.monotonic() + 30)
    assert result.status == "MODEL_INVALID"
    assert result.stop_reason == "objective_mismatch"
    assert_no_solution(result)


@pytest.mark.parametrize("identifier", ["\ud800", "\ud800\udc00", "\U00010000"])
def test_child_keeps_id_code_points(identifier):
    problem = json.loads(fixture("tiny"))
    problem["employees"] = problem["employees"][1:]
    problem["employees"][0]["id"] = identifier
    raw = json.dumps(problem, ensure_ascii=False)
    result = cp_sat.solve_cp_sat(raw)
    assert result.status == "OPTIMAL"
    check_solution(raw, result, 0)
    assert result.assignments[0]["employee_id"] == identifier


def test_zero_deadline_leaves_no_proof(monkeypatch):
    class RejectEncoding(str):
        def encode(self, *args, **kwargs):
            pytest.fail("zero deadline encoded the input")

    def fail_if_started(*args, **kwargs):
        pytest.fail("zero deadline launched a worker")

    monkeypatch.setattr(cp_sat, "Popen", fail_if_started)
    result = cp_sat.solve_cp_sat(RejectEncoding(fixture("tiny")), time_limit_seconds=0)
    assert result.status == "UNKNOWN"
    assert result.stop_reason == "external_time_limit"
    assert_no_solution(result)


def test_external_timeout_kills_and_reaps_child(monkeypatch):
    started = []

    def launch_delayed_worker(_, **options):
        worker = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(20)"], **options
        )
        started.append(worker)
        return worker

    monkeypatch.setattr(cp_sat, "Popen", launch_delayed_worker)
    result = cp_sat.solve_cp_sat(fixture("tiny"), time_limit_seconds=0.2)
    assert result.status == "UNKNOWN"
    assert result.stop_reason == "external_time_limit"
    assert_no_solution(result)
    assert result.elapsed_seconds < 5
    worker, = started
    assert worker.returncode == -9
    with pytest.raises(ChildProcessError):
        os.waitpid(worker.pid, os.WNOHANG)


def test_late_result_during_decode_is_discarded(monkeypatch):
    # Start, pre-launch, before communicate, after communicate, after decode, end.
    instants = iter([0, 0, 0, 0.1, 0.3, 0.3])
    monkeypatch.setattr(cp_sat, "monotonic", lambda: next(instants))

    def launch_worker(_, **options):
        return subprocess.Popen(
            [
                sys.executable, "-c",
                'import sys; sys.stdin.buffer.read(); print(\'{"status":"INFEASIBLE"}\')',
            ],
            **options,
        )

    monkeypatch.setattr(cp_sat, "Popen", launch_worker)
    result = cp_sat.solve_cp_sat(fixture("tiny"), time_limit_seconds=0.2)
    assert result.status == "UNKNOWN"
    assert result.stop_reason == "external_time_limit"
    assert_no_solution(result)


def test_cli_exports_checked_json():
    result = subprocess.run(
        [sys.executable, "-m", "shift.solve", str(FIXTURES / "tiny.json"), "--solver", "cp-sat"],
        cwd=SRC, capture_output=True, text=True, timeout=32, check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["status"] == "OPTIMAL"
    assert payload["objective"] == payload["lower_bound"] == 0
    assert payload["settings"] == {
        "solver": "cp-sat", "random_seed": 1, "num_workers": 1, "time_limit_seconds": 30.0,
    }
    assert 0 <= payload["elapsed_seconds"] <= 30
    assert not check_assignment(fixture("tiny"), payload["assignments"]).violations


def test_cli_rejects_invalid_input_without_printing_a_result(tmp_path):
    invalid = tmp_path / "invalid.json"
    invalid.write_text("[]", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "shift.solve", str(invalid)],
        cwd=SRC, capture_output=True, text=True, timeout=32,
    )
    assert result.returncode == 2
    assert not result.stdout
    assert "expected object" in result.stderr
