import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest

from minilm.checkpoint import CapacityError, CheckpointStore, MANIFEST, MAX_CHECKPOINT
from test_resume import start


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def payloads():
    trainer = start()
    result = []
    for _ in range(3):
        result.append(trainer.dump())
        trainer.update()
    return result


def saved_pair(store):
    return sha(store.read()), sha(store.read("previous"))


def generation_names(root):
    return {path.name for path in root.glob("generation-*.pt")}


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("fault", ["write", "before_manifest_replace"])
def test_enospc_keeps_two_generations_and_allows_retry(tmp_path, payloads, monkeypatch, legacy, fault):
    store = CheckpointStore(tmp_path)
    old, current, candidate = payloads
    if legacy:
        (tmp_path / "previous.pt").write_bytes(old)
        (tmp_path / "last.pt").write_bytes(current)
    else:
        store.save(old)
        store.save(current)
    original = sha(current), sha(old)
    hit = []

    def fail_write(path, contents):
        assert path.name == "checkpoint.pt"
        with path.open("xb") as file:
            file.write(contents[:len(contents) // 2])
            file.flush()
        hit.append(fault)
        raise OSError(errno.ENOSPC, "injected ENOSPC during candidate write")

    original_replace = os.replace

    def fail_replace(source, target):
        if Path(target).name == MANIFEST:
            assert Path(source).is_file()
            assert (tmp_path / f"generation-{sha(candidate)}.pt").is_file()
            hit.append(fault)
            raise OSError(errno.ENOSPC, "injected ENOSPC before manifest replacement")
        original_replace(source, target)

    with monkeypatch.context() as patches:
        if fault == "write":
            patches.setattr(store, "_write_synced", fail_write)
        else:
            patches.setattr(os, "replace", fail_replace)
        with pytest.raises(CapacityError):
            store.save(candidate)
    assert hit == [fault]
    assert saved_pair(CheckpointStore(tmp_path)) == original
    assert not list(tmp_path.glob(".candidate-*"))
    if legacy:
        assert (tmp_path / "last.pt").read_bytes() == current
        assert (tmp_path / "previous.pt").read_bytes() == old

    assert store.save(candidate) == sha(candidate)
    assert saved_pair(store) == (sha(candidate), sha(current))
    assert generation_names(tmp_path) == {f"generation-{sha(raw)}.pt" for raw in (candidate, current)}
    assert not list(tmp_path.glob(".candidate-*"))
    assert not (tmp_path / "last.pt").exists()
    assert not (tmp_path / "previous.pt").exists()


KILL_WRITER = """
import os
from pathlib import Path
import signal
import sys

from minilm import checkpoint

root, input_path, boundary = sys.argv[1:]
store = checkpoint.CheckpointStore(Path(root))
candidate = Path(input_path).read_bytes()
digest = checkpoint.hashlib.sha256(candidate).hexdigest()

def kill():
    os.kill(os.getpid(), signal.SIGKILL)

write = store._write_synced
decode = checkpoint.decode_checkpoint
replace = os.replace
publish = store._publish
prune = store._prune

def on_write(path, contents):
    if path.name == "checkpoint.pt" and boundary == "partial_write":
        write(path, contents[:len(contents) // 2])
        kill()
    write(path, contents)
    if path.name == checkpoint.MANIFEST and boundary == "manifest_written":
        kill()

def on_decode(contents):
    state = decode(contents)
    if boundary == "candidate_validated":
        kill()
    return state

def on_replace(source, target):
    replace(source, target)
    name = Path(target).name
    if (name == checkpoint.MANIFEST and boundary == "manifest_replaced"
            or name == f"generation-{digest}.pt" and boundary == "generation_installed"):
        kill()

def on_publish(*args):
    publish(*args)
    if boundary == "manifest_synced":
        kill()

def on_prune(generations):
    prune(generations)
    if generations and generations[0] == digest and boundary == "old_generation_pruned":
        kill()

store._write_synced = on_write
checkpoint.decode_checkpoint = on_decode
os.replace = on_replace
store._publish = on_publish
store._prune = on_prune
store.save(candidate)
raise AssertionError("requested crash boundary was not reached")
"""


@pytest.mark.parametrize("boundary,committed", [
    ("partial_write", False),
    ("candidate_validated", False),
    ("generation_installed", False),
    ("manifest_written", False),
    ("manifest_replaced", True),
    ("manifest_synced", True),
    ("old_generation_pruned", True),
])
def test_killed_writer_keeps_a_complete_pair_and_allows_retry(tmp_path, payloads, boundary, committed):
    root = tmp_path / "store"
    root.mkdir()
    store = CheckpointStore(root)
    old, current, candidate = payloads
    store.save(old)
    store.save(current)
    input_file = tmp_path / "candidate-input.pt"
    input_file.write_bytes(candidate)

    child = subprocess.run(
        [sys.executable, "-B", "-c", KILL_WRITER, str(root), str(input_file), boundary],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        capture_output=True, text=True, timeout=20, check=False,
    )
    assert child.returncode == -signal.SIGKILL, child.stderr
    assert saved_pair(CheckpointStore(root)) == ((sha(candidate), sha(current)) if committed else (sha(current), sha(old)))
    assert (root / f"generation-{sha(old)}.pt").exists() == (boundary != "old_generation_pruned")
    assert sum(path.stat().st_size for path in root.rglob("*.pt")) <= 3 * MAX_CHECKPOINT

    store.save(candidate)
    assert saved_pair(store) == (sha(candidate), sha(current))
    assert generation_names(root) == {f"generation-{sha(raw)}.pt" for raw in (candidate, current)}
    assert not list(root.glob(".candidate-*"))


def test_legacy_restore_is_read_only_and_checkpoint_payload_format_is_unchanged(tmp_path, payloads):
    old, current, candidate = payloads
    (tmp_path / "previous.pt").write_bytes(old)
    (tmp_path / "last.pt").write_bytes(current)
    store = CheckpointStore(tmp_path)
    trainer = start()
    trainer.restore(store.read())
    assert trainer.step == 1
    assert store.read("previous") == old
    assert {path.name for path in tmp_path.iterdir()} == {"last.pt", "previous.pt"}

    store.save(candidate)
    assert store.read() == candidate
    assert store.read("previous") == current
    assert json.loads((tmp_path / MANIFEST).read_text()) == [sha(candidate), sha(current)]
    trainer.restore(store.read())
    assert trainer.step == 2


def test_benchmark_discard_only_removes_selected_checkpoint(tmp_path, payloads):
    store = CheckpointStore(tmp_path)
    digest = store.save(payloads[0]).encode()
    with pytest.raises(ValueError, match="digest differs"):
        store.discard_benchmark(b"incorrect")
    assert store.read() == payloads[0]
    store.discard_benchmark(digest)
    assert not generation_names(tmp_path)
    with pytest.raises(FileNotFoundError):
        store.read()
