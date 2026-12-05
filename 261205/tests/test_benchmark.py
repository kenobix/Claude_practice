"""Input identity, re-solving, and evidence publication for O4."""

import json
from hashlib import sha256

import pytest

from shift import benchmark, report
from shift.baselines import SearchResult
from shift.checker import check_assignment
from shift.report import ReportError, run_solver


def test_perturbation_changes_only_the_named_availability_and_rechecks_the_new_input():
    original = (benchmark.FIXTURES / "tiny.json").read_bytes().decode("utf-8")
    changed = benchmark.make_unavailable(original, "B", "D1", "early")
    expected = json.loads(original)
    expected["employees"][1]["availability"] = []
    assert json.loads(changed) == expected
    assert sha256(original.encode()).digest() != sha256(changed.encode()).digest()

    before = run_solver(original, "cp-sat")
    after = run_solver(changed, "cp-sat")
    assert before["status"] == after["status"] == "OPTIMAL"
    assert before["objective"] == 0
    assert after["objective"] == 2
    assert check_assignment(changed, before["assignments"]).violations[0].code == "unavailable"
    assert not check_assignment(changed, after["assignments"]).violations
    assert benchmark._compare_solutions(before, after) == {
        "removed": [("B", "D1", "early")],
        "added": [("A", "D1", "early")],
        "objective_delta": 2,
    }


def test_reapplying_the_same_unavailability_is_rejected():
    original = (benchmark.FIXTURES / "tiny.json").read_bytes().decode("utf-8")
    changed = benchmark.make_unavailable(original, "B", "D1", "early")
    with pytest.raises(ValueError, match="existing available"):
        benchmark.make_unavailable(changed, "B", "D1", "early")


def test_no_change_claim_when_one_run_has_no_solution():
    assert benchmark._compare_solutions({"assignments": []}, {"assignments": None}) == {
        "removed": None,
        "added": None,
        "objective_delta": None,
    }


def test_measurement_preserves_raw_json_and_its_hash():
    raw = (benchmark.FIXTURES / "tiny.json").read_text(encoding="utf-8").replace("\n", "\r\n")
    case = benchmark._measure(raw, 0.01, ("brute-force", "greedy"))
    assert case["input_json"] == raw
    assert case["input_sha256"] == sha256(raw.encode()).hexdigest()
    assert case["dimensions"]["variables"] == 2
    assert case["preparation_seconds"] == 0.01
    assert case["runs"]["brute-force"]["status"] == "OPTIMAL"


def test_failed_verification_never_publishes_a_result_file(tmp_path, monkeypatch):
    def rejected():
        raise ReportError("unverified assignment")

    monkeypatch.setattr(benchmark, "measure_benchmark", rejected)
    output = tmp_path / "benchmark.json"
    with pytest.raises(ReportError, match="unverified"):
        benchmark.write_benchmark(output)
    assert list(tmp_path.iterdir()) == []


def test_complete_evidence_is_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "measure_benchmark", lambda: {"fixture": 1})
    output = tmp_path / "benchmark.json"
    benchmark.write_benchmark(output)
    assert json.loads(output.read_text(encoding="utf-8")) == {"fixture": 1}
    monkeypatch.setattr(benchmark, "measure_benchmark", lambda: {"fixture": 2})
    with pytest.raises(FileExistsError):
        benchmark.write_benchmark(output)
    assert json.loads(output.read_text(encoding="utf-8")) == {"fixture": 1}


def test_benchmark_refuses_to_publish_on_solver_side_checker_rejection(tmp_path, monkeypatch):
    raw = (benchmark.FIXTURES / "tiny.json").read_text(encoding="utf-8")
    monkeypatch.setitem(
        report.SOLVERS, "greedy", lambda *_args, **_kwargs: SearchResult(
            "SEARCH_FAILED", stop_reason="checker_rejected"
        ),
    )
    monkeypatch.setattr(benchmark, "measure_benchmark", lambda: benchmark._measure(raw, 0, ("greedy",)))
    output = tmp_path / "benchmark.json"
    with pytest.raises(ReportError, match="checker_rejected"):
        benchmark.write_benchmark(output)
    assert not output.exists()
