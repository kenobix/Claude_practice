from dataclasses import replace
import errno
import json
from pathlib import Path

import pytest
import torch
from torch.nn import functional as F

from minilm.checkpoint import CapacityError, CheckpointStore
from minilm.model import ModelConfig, NextTokenLoss
from minilm.tokenizer import SPECIAL_IDS, ByteBPE
from minilm.train import (
    MODEL_PARAMETER_COUNT, Corpus, PilotConfig, Trainer, decode_checkpoint, load_pilot, make_windows, run_training,
)


CONFIG = PilotConfig("float32", 9, 5, 1, 2, 0.0003, 1e-6, 0.01, 0.999, 100, 100, 1000, 10)
MODEL = ModelConfig(18, 5, 8, 2, 1, 16)
CORPUS = Corpus(((1, 4, 5, 6, 2), (1, 7, 2), (1, 9, 10, 2)), ((1, 4, 2),), {
    "manifest": "fixed-manifest", "train": "fixed-train", "tokenizer": "fixed-vocabulary",
})


def start(config=CONFIG, corpus=CORPUS):
    return Trainer(config, MODEL, corpus, "cpu")


def test_l2_data_windows_preserve_all_targets_and_document_boundaries():
    documents = ("abcdefg", "xy")
    tokenizer = ByteBPE(())
    raw = [(SPECIAL_IDS["<bos>"], *tokenizer.encode(text), SPECIAL_IDS["<eos>"]) for text in documents]
    windows = make_windows(documents, tokenizer, 4)
    actual = [pair for window in windows for pair in zip(window, window[1:])]
    expected = [pair for document in raw for pair in zip(document, document[1:])]
    assert actual == expected
    assert all(2 <= len(window) <= 4 for window in windows)


def test_l2_accumulation_matches_one_batch_weighted_by_valid_tokens():
    accumulated = start()
    single = start(replace(CONFIG, microbatch=2, accumulation_steps=1))
    left = accumulated.update(trace=True)
    right = single.update(trace=True)
    assert left["samples"] == right["samples"]
    assert left["step_tokens"] == right["step_tokens"] == sum(
        len(CORPUS.train[index]) - 1 for index in left["samples"]
    )
    assert left["loss"] == pytest.approx(right["loss"], abs=1e-6)
    for name, value in left["trace"].items():
        if name.startswith("grad/"):
            torch.testing.assert_close(value, right["trace"][name], atol=1e-6, rtol=1e-4)


def test_l2_cpu_loss_matches_legacy_through_adopted_update(monkeypatch):
    project = Path(__file__).resolve().parents[1]
    config, model, corpus = load_pilot(project)

    def legacy_loss(logits, ids, valid):
        pairs = valid[:, :-1] & valid[:, 1:]
        targets = ids[:, 1:].masked_fill(~pairs, -100)
        total = F.cross_entropy(logits[:, :-1].transpose(1, 2), targets, ignore_index=-100, reduction="sum")
        return NextTokenLoss(total, int(pairs.sum().item()))

    def run_one_update():
        trainer = Trainer(config, model, corpus, "cpu")
        assert sum(parameter.numel() for parameter in trainer.model.parameters()) == MODEL_PARAMETER_COUNT
        logits_gradients = []

        def capture_logits(_module, _args, logits):
            logits.register_hook(lambda gradient: logits_gradients.append(gradient.detach()))

        with trainer.model.register_forward_hook(capture_logits):
            result = trainer.update(trace=True)
        assert len(logits_gradients) == config.accumulation_steps
        result["trace"].update({f"logits_grad/{i}": gradient for i, gradient in enumerate(logits_gradients)})
        return result

    current = run_one_update()
    monkeypatch.setattr("minilm.train.next_token_loss", legacy_loss)
    legacy = run_one_update()
    assert current["samples"] == legacy["samples"]
    assert current["step_tokens"] == legacy["step_tokens"]
    assert current["step_tokens"] < config.microbatch * config.accumulation_steps * (config.sequence_length - 1)
    assert current["trace"].keys() == legacy["trace"].keys()
    maxima = {}
    for name, expected in legacy["trace"].items():
        actual = current["trace"][name]
        torch.testing.assert_close(actual, expected, atol=1e-5, rtol=1e-4, msg=lambda msg: f"{name}: {msg}")
        group = name.split("/", 1)[0]
        maxima[group] = max(maxima.get(group, 0.0), (actual - expected).abs().max().item())
    print(json.dumps({
        "id": "L2-CPU-LOSS-EQUIVALENCE",
        "tokens": current["step_tokens"],
        "legacy_loss": legacy["loss"],
        "current_loss": current["loss"],
        "comparisons": len(current["trace"]),
        "max_abs": maxima,
    }, sort_keys=True))


def test_l2_resume_matches_optimizer_scheduler_counters_samples_and_rng(tmp_path):
    storage = CheckpointStore(tmp_path)
    uninterrupted = start()
    wanted_order = [uninterrupted.update()["samples"] for _ in range(6)]
    expected = decode_checkpoint(uninterrupted.dump())
    expected_next_rng = torch.rand(3)

    split = start()
    prefix = [split.update()["samples"] for _ in range(2)]
    assert split.epoch == 1
    original = split.dump()
    storage.save(original)
    torch.rand(17)
    resumed = start()
    resumed.restore(storage.read())
    suffix = [resumed.update()["samples"] for _ in range(4)]
    got = decode_checkpoint(resumed.dump())
    assert prefix + suffix == wanted_order
    for field in ("step", "tokens", "epoch", "offset", "scheduler", "signature"):
        assert got[field] == expected[field]
    for name, tensor in expected["model"].items():
        torch.testing.assert_close(got["model"][name], tensor, atol=0, rtol=0)
    assert got["optimizer"]["param_groups"] == expected["optimizer"]["param_groups"]
    for key, state in expected["optimizer"]["state"].items():
        for name, tensor in state.items():
            torch.testing.assert_close(got["optimizer"]["state"][key][name], tensor, atol=0, rtol=0)
    torch.testing.assert_close(got["cpu_rng"], expected["cpu_rng"], atol=0, rtol=0)
    torch.testing.assert_close(torch.rand(3), expected_next_rng, atol=0, rtol=0)
    storage.save(resumed.dump())
    assert storage.read("previous") == original


@pytest.mark.parametrize("key", ["train", "tokenizer"])
def test_l2_restore_rejects_different_input_identity(key):
    payload = start().dump()
    foreign = start(corpus=replace(CORPUS, identity={**CORPUS.identity, key: "changed"}))
    with pytest.raises(ValueError, match="differs"):
        foreign.restore(payload)
    assert foreign.step == foreign.tokens == 0


def test_l2_cooperative_deadline_stops_and_saves_at_update_boundary(tmp_path):
    trainer = start()
    store = CheckpointStore(tmp_path)
    events = []
    reason = run_training(
        trainer, store.save, events.append, lambda: False,
        clock=lambda: CONFIG.max_seconds if trainer.step >= 2 else 0,
    )
    saved = decode_checkpoint(store.read())
    assert reason == events[-1]["reason"] == "time_limit"
    assert saved["step"] == 2
    assert saved["deadline"] == CONFIG.max_seconds


def test_l2_nonfinite_gradient_does_not_update_or_replace_checkpoint(tmp_path):
    trainer = start()
    trainer.update()
    old = trainer.dump()
    store = CheckpointStore(tmp_path)
    store.save(old)
    handle = trainer.model.token_embedding.weight.register_hook(lambda grad: torch.full_like(grad, float("nan")))
    try:
        assert run_training(trainer, store.save, lambda _: None, lambda: False) == "nonfinite"
    finally:
        handle.remove()
    assert trainer.step == 1 and store.read() == old


def test_l2_save_capacity_failure_preserves_two_generations(tmp_path, monkeypatch):
    trainer = start()
    store = CheckpointStore(tmp_path)
    before = trainer.dump()
    store.save(before)
    trainer.update()
    current = trainer.dump()
    store.save(current)
    trainer.update()

    def fail_write(_):
        raise OSError(errno.ENOSPC, "injected full device")

    monkeypatch.setattr("minilm.checkpoint.os.fsync", fail_write)
    with pytest.raises(CapacityError):
        store.save(trainer.dump())
    assert store.read() == current
    assert store.read("previous") == before


def test_l2_partial_write_interruption_preserves_last_checkpoint(tmp_path):
    trainer = start()
    store = CheckpointStore(tmp_path)
    before = trainer.dump()
    digest = store.save(before)
    trainer.update()
    assert store.interrupted_save(trainer.dump()) == digest
    assert store.read() == before
    assert {path.name for path in tmp_path.iterdir()} == {"generations.json", f"generation-{digest}.pt"}


def test_l2_fail_capacity_preflight_before_first_update(tmp_path):
    trainer = start()
    store = CheckpointStore(tmp_path, free_space=lambda _: 0)
    assert run_training(trainer, store.save, lambda _: None, lambda: False) == "disk_space"
    assert trainer.step == 0 and not list(tmp_path.iterdir())


def test_l2_token_budget_stops_before_oversized_update(tmp_path):
    trainer = start(replace(CONFIG, max_tokens=1))
    store = CheckpointStore(tmp_path)
    assert run_training(trainer, store.save, lambda _: None, lambda: False) == "token_limit"
    assert trainer.step == trainer.tokens == 0
    assert decode_checkpoint(store.read())["tokens"] == 0


def test_l2_stop_request_saves_at_boundary(tmp_path):
    trainer = start()
    store = CheckpointStore(tmp_path)
    reason = run_training(trainer, store.save, lambda _: None, lambda: trainer.step >= 2)
    assert reason == "signal"
    assert decode_checkpoint(store.read())["step"] == 2
