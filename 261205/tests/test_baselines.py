import json
import sys
from dataclasses import asdict
from pathlib import Path
from subprocess import Popen

import pytest

from shift import baselines
from shift.baselines import SearchResult, brute_force, greedy
from shift.checker import CheckResult, Violation, check_assignment
from shift.schema import SchemaError

FIXTURES = Path(__file__).parents[1] / "fixtures"
TINY = (FIXTURES / "tiny.json").read_text(encoding="utf-8")
TRAP = (FIXTURES / "greedy_trap.json").read_text(encoding="utf-8")
UNAVAILABLE = (FIXTURES / "all_unavailable.json").read_text(encoding="utf-8")
I64_MAX = 9_223_372_036_854_775_807


def assert_checked(source, result, objective):
    assert result.assignments is not None
    assert type(result.objective) is int
    assert result.objective == objective
    assert check_assignment(source, result.assignments) == CheckResult((), objective)


def test_exhaustive_compares_all_candidates_using_the_original_json(monkeypatch):
    observed = []

    def record(original, rows):
        assert original == TINY
        observed.append(tuple(row["employee_id"] for row in rows))
        return check_assignment(original, rows)

    monkeypatch.setattr(baselines, "check_assignment", record)
    result = baselines._brute_force(TINY)
    assert result.status == "OPTIMAL"
    assert result.candidates_checked == 4
    assert set(observed) == {(), ("A",), ("B",), ("A", "B")}
    assert_checked(TINY, result, 0)


def test_greedy_failure_does_not_prove_infeasibility():
    assert greedy(TRAP) == SearchResult("SEARCH_FAILED", stop_reason="unfilled_slot")

    result = brute_force(TRAP)
    assert result.status == "OPTIMAL"
    assert result.candidates_checked == 8
    assert result.assignments == [
        {"employee_id": "B", "day": "D1", "shift_id": "early"},
        {"employee_id": "A", "day": "D1", "shift_id": "late"},
    ]
    assert_checked(TRAP, result, 0)


def test_all_unavailable_is_proven_infeasible_after_empty_candidate():
    assert brute_force(UNAVAILABLE) == SearchResult("INFEASIBLE", candidates_checked=1)
    assert greedy(UNAVAILABLE) == SearchResult("SEARCH_FAILED", stop_reason="unfilled_slot")


def reversed_json(value):
    if isinstance(value, dict):
        return {key: reversed_json(item) for key, item in reversed(list(value.items()))}
    if isinstance(value, list):
        return [reversed_json(item) for item in reversed(value)]
    return value


@pytest.mark.parametrize("solver", [brute_force, greedy])
@pytest.mark.parametrize("source", [TINY, TRAP, UNAVAILABLE])
def test_input_order_does_not_change_the_result(solver, source):
    assert solver(source) == solver(json.dumps(reversed_json(json.loads(source))))


@pytest.mark.parametrize(("solver", "status"), [(brute_force, "OPTIMAL"), (greedy, "FEASIBLE")])
def test_equal_minima_are_allowed(solver, status):
    problem = json.loads(TINY)
    problem["employees"][0]["day_off"] = []
    source = json.dumps(problem)
    for employee_id in ("A", "B"):
        rows = [{"employee_id": employee_id, "day": "D1", "shift_id": "early"}]
        assert check_assignment(source, rows) == CheckResult((), 0)
    result = solver(source)
    assert result.status == status
    assert_checked(source, result, 0)


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_close_objectives_above_float_precision(solver):
    problem = json.loads(TINY)
    for employee, value in zip(problem["employees"], (2**53, 2**53 + 1)):
        employee["day_off"][0]["weight"] = value
    source = json.dumps(problem)
    result = solver(source)
    assert_checked(source, result, 2**53)
    assert result.assignments[0]["employee_id"] == "A"


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_work_time_and_objective_at_signed_limit(solver):
    problem = json.loads(TINY)
    problem["shifts"][0]["minutes"] = I64_MAX
    worker = problem["employees"][0]
    worker["max_minutes"] = I64_MAX
    worker["day_off"][0]["weight"] = I64_MAX
    source = json.dumps(problem)
    result = solver(source)
    assert_checked(source, result, I64_MAX)


def test_greedy_uses_period_limit_and_exact_staffing_across_days():
    problem = json.loads(TINY)
    problem["employees"][0]["day_off"] = []
    problem["days"].append("D2")
    problem["slots"].append({"day": "D2", "shift_id": "early", "required": 1})
    for employee in problem["employees"]:
        employee["availability"].append({"day": "D2", "shift_id": "early"})
    source = json.dumps(problem)
    result = greedy(source)
    assert result.status == "FEASIBLE"
    assert [row["employee_id"] for row in result.assignments] == ["A", "B"]
    assert_checked(source, result, 0)


def test_greedy_discards_rows_if_the_independent_checker_rejects_them(monkeypatch):
    def reject(original, rows):
        assert original == TINY and len(rows) == 1
        return CheckResult((Violation("unavailable"),), 0)

    monkeypatch.setattr(baselines, "check_assignment", reject)
    assert baselines._greedy(TINY) == SearchResult(
        "SEARCH_FAILED", candidates_checked=1, stop_reason="checker_rejected"
    )


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_empty_problem_accepts_empty_assignment(solver):
    source = '{"schema_version":1,"days":[],"shifts":[],"slots":[],"employees":[]}'
    result = solver(source)
    assert result.assignments == []
    assert_checked(source, result, 0)


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_zero_demand_accepts_empty_assignment(solver):
    problem = json.loads(TINY)
    problem["slots"][0]["required"] = 0
    source = json.dumps(problem)
    result = solver(source)
    assert result.assignments == []
    assert_checked(source, result, 0)


def test_candidate_limit_counts_available_assignments_before_enumerating():
    problem = json.loads(TINY)
    template = problem["employees"][0]
    problem["employees"] = [{**template, "id": str(index)} for index in range(17)]
    assert brute_force(json.dumps(problem)) == SearchResult("UNKNOWN", stop_reason="candidate_limit")


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_zero_time_budget_does_not_start_a_worker(solver, monkeypatch):
    def unexpected_worker(*args, **kwargs):
        pytest.fail("started a worker with a zero time budget")

    monkeypatch.setattr(baselines, "Popen", unexpected_worker)
    assert solver(TINY, time_limit_seconds=0) == SearchResult("UNKNOWN", stop_reason="time_limit")


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_timeout_kills_and_reaps_a_worker_during_check(solver, monkeypatch, tmp_path):
    processes = []
    reached_checker = tmp_path / "reached-checker"

    def start_stalled_worker(command, **kwargs):
        assert command[-1] == solver.__name__
        stalled = """
import sys
from pathlib import Path
from time import sleep
from shift import baselines

def stall(_problem_json, _rows):
    Path(sys.argv[2]).touch()
    sleep(60)

baselines.check_assignment = stall
baselines._worker(sys.argv[1])
"""
        worker = Popen(
            [sys.executable, "-E", "-S", "-B", "-c", stalled, solver.__name__, str(reached_checker)],
            **kwargs,
        )
        processes.append(worker)
        return worker

    monkeypatch.setattr(baselines, "Popen", start_stalled_worker)
    result = solver(TINY, time_limit_seconds=1)
    assert result == SearchResult("UNKNOWN", stop_reason="time_limit")
    assert reached_checker.is_file()
    worker, = processes
    assert worker.returncode is not None and worker.returncode != 0


@pytest.mark.parametrize(
    ("solver", "late_result"),
    [
        (brute_force, SearchResult("OPTIMAL", [], 0, 1)),
        (brute_force, SearchResult("INFEASIBLE", candidates_checked=1)),
        (greedy, SearchResult("FEASIBLE", [], 0, 1)),
        (greedy, SearchResult("SEARCH_FAILED", stop_reason="unfilled_slot")),
    ],
)
def test_late_worker_output_does_not_determine_result(solver, late_result, monkeypatch):
    elapsed = 0.0

    class LateWorker:
        returncode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def communicate(self, raw, *, timeout):
            nonlocal elapsed
            assert raw == TINY.encode()
            assert timeout == 1.0
            elapsed = 1.0
            return json.dumps(asdict(late_result)).encode(), None

        def poll(self):
            return self.returncode

    monkeypatch.setattr(baselines, "monotonic", lambda: elapsed)
    monkeypatch.setattr(baselines, "Popen", lambda *args, **kwargs: LateWorker())
    assert solver(TINY, time_limit_seconds=1) == SearchResult("UNKNOWN", stop_reason="time_limit")


@pytest.mark.parametrize("solver", [brute_force, greedy])
@pytest.mark.parametrize("bad_limit", [-1, 30.01, True, float("nan"), float("inf")])
def test_time_limit_cannot_exceed_approved_budget(solver, bad_limit):
    with pytest.raises(ValueError, match="time_limit_seconds"):
        solver(TINY, time_limit_seconds=bad_limit)


@pytest.mark.parametrize("solver", [brute_force, greedy])
def test_invalid_problem_is_distinct_from_search_status(solver):
    with pytest.raises(SchemaError):
        solver("{}")


@pytest.mark.parametrize("solver", [brute_force, greedy])
@pytest.mark.parametrize("employee_id", ["夜勤𠮷", "\ud83d\ude00"], ids=["unicode", "adjacent-surrogates"])
def test_worker_preserves_unicode_ids_and_original_json_validation(solver, employee_id):
    problem = json.loads(TINY)
    problem["employees"][1]["id"] = employee_id
    source = json.dumps(problem, ensure_ascii=False)
    result = solver(source)
    assert_checked(source, result, 0)
    assert result.assignments[0]["employee_id"] == employee_id
    with pytest.raises(SchemaError, match="duplicate JSON member"):
        solver(source.replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1', 1))
