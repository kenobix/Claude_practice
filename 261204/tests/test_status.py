"""Public result acceptance for the solver status and proof boundaries."""

import json
from pathlib import Path

import pytest

from shift.baselines import SearchResult
from shift.cp_sat import CpSatResult
from shift.report import ReportError, adapt_result, run_solver


TINY = (Path(__file__).resolve().parents[1] / "fixtures" / "tiny.json").read_text(encoding="utf-8")
A = {"employee_id": "A", "day": "D1", "shift_id": "early"}
B = {"employee_id": "B", "day": "D1", "shift_id": "early"}


@pytest.mark.parametrize(
    ("native", "assignments", "objective", "bound", "gap"),
    [
        (CpSatResult("OPTIMAL", [B], 0, 0), [B], 0, 0, 0),
        (CpSatResult("FEASIBLE", [A], 2, stop_reason="solver_incomplete"), [A], 2, None, None),
        (CpSatResult("INFEASIBLE"), None, None, None, None),
        (CpSatResult("UNKNOWN", stop_reason="external_time_limit"), None, None, None, None),
        (CpSatResult("MODEL_INVALID", stop_reason="model_validation"), None, None, None, None),
    ],
    ids=("optimal", "feasible", "infeasible", "unknown", "model-invalid"),
)
def test_fixed_status_adapter(native, assignments, objective, bound, gap):
    result = adapt_result(TINY, native)
    assert result.status == native.status
    assert result.stop_reason == native.stop_reason
    assert result.assignments == assignments
    assert result.objective == objective
    assert result.lower_bound == bound
    assert result.relative_gap == gap
    assert result.violation_count == (None if assignments is None else 0)


@pytest.mark.parametrize("status", ("INFEASIBLE", "UNKNOWN", "MODEL_INVALID"))
@pytest.mark.parametrize("field", ("assignments", "objective", "lower_bound"))
def test_cannot_publish_leftover_solution_data(status, field):
    values = {"assignments": [B], "objective": 0, "lower_bound": 0}
    with pytest.raises(ReportError, match="carried solution data"):
        adapt_result(TINY, CpSatResult(status, **{field: values[field]}))


@pytest.mark.parametrize(
    "rows", (None, [], [A, B], [B, B], [{"employee_id": "missing", "day": "D1", "shift_id": "early"}])
)
def test_even_optimal_status_must_pass_assignment_checker(rows):
    with pytest.raises(ReportError, match="independent checker rejected"):
        adapt_result(TINY, CpSatResult("OPTIMAL", rows, 0, 0))


@pytest.mark.parametrize("objective", (1, False, 0.0, None))
def test_solver_objective_must_be_the_checked_integer(objective):
    with pytest.raises(ReportError, match="integer objective"):
        adapt_result(TINY, CpSatResult("FEASIBLE", [B], objective))


@pytest.mark.parametrize("bound", (-1, 3, True, 1.0))
def test_inconsistent_or_inexact_bound_is_rejected(bound):
    with pytest.raises(ReportError, match="lower bound"):
        adapt_result(TINY, CpSatResult("FEASIBLE", [A], 2, bound))


def test_optimal_bound_must_prove_equality():
    with pytest.raises(ReportError, match="different lower bound"):
        adapt_result(TINY, CpSatResult("OPTIMAL", [A], 2, 1))


def test_missing_bound_is_not_zero_gap():
    result = adapt_result(TINY, CpSatResult("FEASIBLE", [A], 2))
    assert result.lower_bound is result.lower_bound_source is result.relative_gap is None


def test_reported_gap_subtracts_exact_integers_before_dividing():
    problem = json.loads(TINY)
    objective = 2**53 + 1
    problem["employees"][0]["day_off"][0]["weight"] = objective
    problem["employees"][1]["day_off"][0]["weight"] = objective - 1
    result = adapt_result(
        json.dumps(problem), CpSatResult("FEASIBLE", [A], objective), derive_bound=True
    )
    assert result.lower_bound == 2**53
    assert result.relative_gap == 1 / objective > 0


def test_verified_slot_relaxation_is_a_bound_without_changing_status():
    result = adapt_result(TINY, CpSatResult("FEASIBLE", [A], 2), derive_bound=True)
    assert result.status == "FEASIBLE"
    assert result.lower_bound == 0
    assert result.lower_bound_source == "slot_relaxation"
    assert result.relative_gap == 1


def test_slot_relaxation_respects_demand_and_availability():
    problem = json.loads(TINY)
    problem["slots"][0]["required"] = 2
    problem["employees"].append({"id": "C", "max_minutes": 0, "availability": [], "day_off": []})
    # C would lower the bound if an unavailable employee were counted.
    result = adapt_result(json.dumps(problem), CpSatResult("FEASIBLE", [A, B], 2), derive_bound=True)
    assert result.lower_bound == 2
    assert result.relative_gap == 0
    assert result.status == "FEASIBLE"


def test_greedy_failure_is_not_an_infeasibility_proof():
    result = adapt_result(TINY, SearchResult("SEARCH_FAILED", stop_reason="unfilled_slot"))
    assert result.status == "SEARCH_FAILED"
    assert result.stop_reason == "unfilled_slot"
    assert result.assignments is result.objective is result.relative_gap is None


@pytest.mark.parametrize(("method", "status"), [("brute-force", "OPTIMAL"), ("greedy", "FEASIBLE")])
def test_public_runner_uses_the_same_verification_boundary(method, status):
    result = run_solver(TINY, method)
    assert result["status"] == status
    assert result["assignments"] == [B]
    assert result["objective"] == result["lower_bound"] == result["violation_count"] == 0
    assert result["elapsed_seconds"] >= 0
    assert result["verification_seconds"] >= 0
    assert result["settings"]["solver"] == method


@pytest.mark.parametrize(
    "raw",
    [
        CpSatResult("MODEL_INVALID", stop_reason="checker_rejected"),
        CpSatResult("MODEL_INVALID", stop_reason="objective_mismatch"),
        SearchResult("SEARCH_FAILED", stop_reason="checker_rejected"),
    ],
)
def test_dropped_invalid_solver_candidates_still_block_publication(raw):
    with pytest.raises(ReportError, match="solver-side verification rejected"):
        adapt_result(TINY, raw)


def test_feasible_result_cannot_publish_an_unverified_claim_about_the_lower_bound():
    # B has weight zero, so the proposed lower bound of 1 is incorrect.
    with pytest.raises(ReportError, match="unverified lower bound"):
        adapt_result(TINY, CpSatResult("FEASIBLE", [A], 2, 1))


@pytest.mark.parametrize(
    "result",
    [
        CpSatResult("INFEASIBLE", stop_reason="external_time_limit"),
        CpSatResult("OPTIMAL", [B], 0, 0, stop_reason="external_time_limit"),
        SearchResult("INFEASIBLE", stop_reason="candidate_limit"),
        SearchResult("FEASIBLE", [B], 0, stop_reason="time_limit"),
        CpSatResult("INFEASIBLE", stop_reason="solver_incomplete"),
    ],
)
def test_external_stop_or_incomplete_search_cannot_publish_false_proof(result):
    with pytest.raises(ReportError, match="conclusive status"):
        adapt_result(TINY, result)
