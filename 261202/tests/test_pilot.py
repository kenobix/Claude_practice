from dataclasses import replace
import math

import pytest

from minilm import pilot
from minilm.train import decode_checkpoint
from test_resume import CONFIG, CORPUS, MODEL


@pytest.mark.parametrize("change,reason", [
    ({}, None),
    ({"used_mib": 8499}, None),
    ({"used_mib": 8500}, "vram_limit"),
    ({"available_kib": 3 * 1024**2 - 1}, "memory_limit"),
    ({"temperature_c": 80}, "temperature_limit"),
    ({"power_w": 301}, "power_limit"),
    ({"swap_used_kib": 3}, "swap_changed"),
    ({"swap_used_kib": 5}, "swap_changed"),
])
def test_resource_boundaries(change, reason):
    state = {"total_mib": 10000, "used_mib": 1000, "available_kib": 3 * 1024**2,
             "temperature_c": 79, "power_w": 300, "power_limit_w": 300, "swap_used_kib": 4}
    assert pilot.resource_limit({**state, **change}, 4) == reason


def test_core_pin_rejects_changed_code(tmp_path):
    (tmp_path / "configs").mkdir()
    for name in ("l2-gpu-recheck.sha256", "l2-active.sha256"):
        path = tmp_path / "configs" / name
        path.write_bytes((pilot.PROJECT / "configs" / name).read_bytes())
    active = tmp_path / "configs/l2-active.sha256"
    for line in active.read_text().splitlines():
        _, name = line.split("  ", 1)
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((pilot.PROJECT / name).read_bytes())
    pilot.verify_core(tmp_path)

    config = tmp_path / "configs/pilot.json"
    config.write_bytes(config.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="file SHA-256 differs: configs/pilot.json"):
        pilot.verify_core(tmp_path)
    active.write_bytes(active.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="L2 active manifest SHA-256 differs"):
        pilot.verify_core(tmp_path)
    historical = tmp_path / "configs/l2-gpu-recheck.sha256"
    historical.write_bytes(historical.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="GPU-rechecked manifest SHA-256 differs"):
        pilot.verify_core(tmp_path)


@pytest.mark.parametrize("stop", ["token_limit", "slot_limit", "swap_changed"])
def test_production_training_boundaries(monkeypatch, tmp_path, stop):
    config = replace(CONFIG, max_tokens=9 if stop == "token_limit" else 1000,
                     max_seconds=7200, evaluate_every=1, save_every=100)
    trainer = pilot.TimedTrainer(config, MODEL, CORPUS, "cpu")
    saves, events = [], []
    monkeypatch.setattr(pilot, "emit", events.append)
    monkeypatch.setattr(pilot.torch.cuda, "max_memory_allocated", lambda: 0)
    monkeypatch.setattr(pilot.torch.cuda, "max_memory_reserved", lambda: 0)

    def exchange(endpoint, volume, operation, payload):
        assert (endpoint, volume, operation) == (tmp_path, "production", "save")
        saves.append(decode_checkpoint(payload))
        return pilot.digest(payload).encode()

    def monitor():
        if stop == "swap_changed" and trainer.step == 1:
            raise pilot.ResourceStop(stop)

    def clock():
        return pilot.BOOT + (pilot.WORK_SECONDS if stop == "slot_limit" and trainer.step == 1 else 0)

    class Monitor:
        check = staticmethod(monitor)

    monkeypatch.setattr(pilot, "exchange", exchange)
    result = pilot.train(trainer, tmp_path, Monitor(), lambda: 0, clock=clock)
    assert result == {"token_limit": 0, "slot_limit": 124, "swap_changed": 1}[stop]
    assert events[-1]["reason"] == stop
    assert events[-1]["step"] == 1
    assert 0 < events[-1]["tokens"] <= config.max_tokens
    assert [state["step"] for state in saves] == ([0] if stop == "swap_changed" else [0, 1])
    assert saves[0]["tokens"] == 0 and not saves[0]["optimizer"]["state"]
    if stop == "token_limit":
        [evaluation] = [event for event in events if event["event"] == "evaluation"]
        assert evaluation["split"] == "validation" and evaluation["tokens"] == 2
        assert evaluation["perplexity"] == math.exp(evaluation["mean_loss"])
