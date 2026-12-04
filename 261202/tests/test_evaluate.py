import json
import math
from types import SimpleNamespace

import pytest
import torch

from minilm import evaluate
from minilm.checkpoint import CheckpointStore
from minilm.tokenizer import ByteBPE
from test_resume import CONFIG, MODEL, start


WINDOWS = ((1, 3, 2), (1, 4, 3, 2))


def score(predict, windows=WINDOWS):
    return evaluate.score(predict, windows, 4, 2, budget=lambda: None, atol=1e-9, rtol=1e-12)


def budget():
    return SimpleNamespace(check=lambda: None)


def test_cpu_nll_matches_independent_weighted_reference_excluding_padding_and_boundaries():
    def predict(ids, valid):
        logits = torch.arange(1, 6, dtype=torch.float64).log().repeat(*ids.shape, 1)
        logits[:, :-1][~(valid[:, :-1] & valid[:, 1:])] = float("nan")
        logits[:, -1] = float("nan")
        return logits

    result = score(predict)
    expected = math.fsum(math.log(15 / (target + 1)) for target in (3, 2, 4, 3, 2))
    assert result["tokens"] == 5
    assert result["nll"] == pytest.approx(expected, abs=1e-12)
    assert result["reference_nll"] == pytest.approx(expected, abs=1e-12)
    assert result["mean_nll"] == pytest.approx(expected / 5)
    assert result["perplexity"] == pytest.approx(math.exp(expected / 5))


def test_laplace_unigram_counts_only_train_prediction_targets():
    counts = evaluate.unigram_counts(WINDOWS, 6)
    assert counts.tolist() == [0, 0, 2, 2, 1, 0]
    result = score(evaluate.unigram_predictor(counts, 1), ((1, 5, 2),))
    assert result["tokens"] == 2
    assert result["nll"] == pytest.approx(math.log(11 / 1) + math.log(11 / 3))


@pytest.mark.parametrize("windows", [(), ((1,),)])
def test_denominator_zero_is_rejected(windows):
    def predict(ids, _valid):
        return torch.zeros(*ids.shape, 5)
    with pytest.raises(ValueError, match="empty denominator|no valid"):
        score(predict, windows)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_scored_logits_are_rejected(value):
    def predict(ids, _valid):
        logits = torch.zeros(*ids.shape, 5)
        logits[0, 0, 4] = value
        return logits
    with pytest.raises(ValueError, match="non-finite logits"):
        score(predict)


def test_overflow_in_perplexity_is_rejected():
    with pytest.raises(ValueError, match="non-finite perplexity"):
        evaluate.metrics(1000, 1)


def test_initial_state_matches_training_initialization_and_weights_are_unchanged():
    model = evaluate.initial_model(MODEL, CONFIG.seed)
    expected = evaluate.tensor_fingerprint(start().model.state_dict())
    assert evaluate.tensor_fingerprint(model.state_dict()) == expected
    policy = {"reference_atol": 1e-9, "reference_rtol": 1e-12}
    assert evaluate.score_model(model, WINDOWS, CONFIG, policy, budget(), expected)["weights_unchanged"]

    def change_weight(module, _inputs, _output):
        module.token_embedding.weight[0, 0] += 1

    with model.register_forward_hook(change_weight), pytest.raises(ValueError, match="weights changed"):
        evaluate.score_model(model, WINDOWS, CONFIG, policy, budget(), expected)


def test_checkpoint_hash_and_counters_are_checked_before_weights_are_accepted(tmp_path):
    trainer = start()
    payload = trainer.dump()
    path = tmp_path / "last.pt"
    path.write_bytes(payload)
    entry = {"generation": "last", "sha256": evaluate.sha256(payload), "step": 0, "tokens": 0}
    store = CheckpointStore(tmp_path)
    assert evaluate.load_weights(store, entry, trainer.signature).keys() == trainer.model.state_dict().keys()
    with pytest.raises(ValueError, match="counters differ"):
        evaluate.load_weights(store, {**entry, "step": 1}, trainer.signature)
    with pytest.raises(ValueError, match="signature"):
        evaluate.load_weights(store, entry, {**trainer.signature, "data": {}})
    path.write_bytes(payload + b"modified")
    with pytest.raises(ValueError, match="checkpoint SHA-256"):
        evaluate.load_weights(store, entry, trainer.signature)


def test_validation_selection_uses_only_candidates_and_earlier_step_on_exact_tie():
    candidates = {"later": {"step": 1345}, "earlier": {"step": 1300}}
    results = {name: {"mean_nll": loss} for name, loss in (("later", .2), ("earlier", .3), ("unigram", .1))}
    assert evaluate.select_checkpoint(results, candidates) == "later"
    results["earlier"]["mean_nll"] = .2
    assert evaluate.select_checkpoint(results, candidates) == "earlier"


def test_unapproved_test_command_stops_before_running_evaluation(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.argv", ["evaluate", "--split", "test", "--run", str(tmp_path),
                                   "--checkpoints", str(tmp_path)])
    monkeypatch.setattr(evaluate, "run_evaluation", lambda _args: pytest.fail("unapproved evaluation"))
    with pytest.raises(SystemExit, match="2"):
        evaluate.main()


def test_frozen_selection_requires_approved_hash_and_unchanged_identity(tmp_path):
    candidates = {"step_1345": {"step": 1345}}
    identity = {"config": "fixed"}
    record = {"identity": identity, "selected": "step_1345", "selected_checkpoint": candidates["step_1345"]}
    raw = json.dumps(record).encode()
    (tmp_path / evaluate.FROZEN).write_bytes(raw)
    assert evaluate.read_frozen(tmp_path, evaluate.sha256(raw), identity, candidates) == record
    with pytest.raises(ValueError, match="SHA-256"):
        evaluate.read_frozen(tmp_path, "incorrect", identity, candidates)
    with pytest.raises(ValueError, match="identity differs"):
        evaluate.read_frozen(tmp_path, evaluate.sha256(raw), {"config": "modified"}, candidates)


def test_held_split_hash_guard_uses_fake_data(tmp_path):
    relative = evaluate.SPLIT_PATHS["test"]
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    raw = b'{"split":"test","text":"fixture"}\n'
    path.write_bytes(raw)
    policy = {"test_sha256": evaluate.sha256(raw), "test_documents": 1}
    windows = evaluate.load_test_windows(tmp_path, ByteBPE(()), 4, policy)
    assert sum(len(window) - 1 for window in windows) == len("fixture") + 1
    path.write_bytes(raw.replace(b"fixture", b"modified"))
    with pytest.raises(ValueError, match="test input SHA-256"):
        evaluate.load_test_windows(tmp_path, ByteBPE(()), 4, policy)


def test_fixed_examples_stop_at_eos_and_take_lowest_eligible_id():
    class Model:
        config = SimpleNamespace(context_length=8)

        def __call__(self, ids):
            scores = torch.zeros(*ids.shape, 259)
            scores[:, -1, :2] = 100
            if ids.shape[1] == 1:
                scores[:, -1, 68:70] = 10
            return scores

    examples = evaluate.fixed_examples(Model(), ByteBPE(()), {"prompts": [""], "max_new_tokens": 4}, budget())
    assert examples == [{"prompt": "", "token_ids": [68], "continuation": "A", "stop": "eos"}]
