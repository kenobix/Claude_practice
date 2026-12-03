import hashlib
import json
from pathlib import Path
import sys

import pytest

from minilm import tokenizer, training_input
from minilm.tokenizer import BASE_SIZE, BYTE_OFFSET, SPECIAL_IDS, ByteBPE, train
from minilm.tokenizer_reference import from_merge_table


@pytest.fixture
def trained():
    return train(["<pad> <bos> <eos> | 東京へ。", "aaaa café cafe\u0301", "東京から。 <pad>"], 330, 1)


@pytest.mark.parametrize(
    "text",
    [
        "",
        " \t\r\n\f \v ",
        "未知の字🧑🏽‍🔬 𓀀 \U0010ffff",
        "cafe\u0301 café\n\u3000",
        "\x00\x1c\x7f\xa0",
        "<pad><bos><eos> <pad> <bos> <eos>",
    ],
)
def test_l0_tokenizer_roundtrip_and_reference(trained, text):
    ids = trained.encode(text)
    assert trained.decode(ids) == text
    assert set(ids).isdisjoint(SPECIAL_IDS.values())
    reference = from_merge_table(trained)
    assert reference.encode(text, add_special_tokens=False).ids == ids
    assert reference.decode(ids) == text


def test_l0_tokenizer_reference_uses_fixed_byte_and_special_ids():
    assert SPECIAL_IDS == {"<pad>": 0, "<bos>": 1, "<eos>": 2}
    byte_only = ByteBPE([])
    assert byte_only.encode("Aé") == [68, 198, 172]
    assert from_merge_table(byte_only).encode("Aé", add_special_tokens=False).ids == [68, 198, 172]
    with pytest.raises(ValueError, match="not a text token"):
        byte_only.decode([0])


def test_l0_tokenizer_tied_pairs_use_id_order():
    a, b = ord("a") + BYTE_OFFSET, ord("b") + BYTE_OFFSET
    first = train(["ba", "ab"], BASE_SIZE + 1, 1)
    second = train(["ab", "ba"], BASE_SIZE + 1, 1)
    assert first.merges == second.merges == ((a, b),)
    assert first.encode("ab ba") == [BASE_SIZE, ord(" ") + BYTE_OFFSET, b, a]


def test_l0_tokenizer_merges_overlapping_occurrences_left_to_right():
    a = ord("a") + BYTE_OFFSET
    tokenizer = train(["aaaaa"], BASE_SIZE + 1, 1)
    assert tokenizer.merges == ((a, a),)
    assert tokenizer.encode("aaaaa") == [BASE_SIZE, BASE_SIZE, a]


def test_l0_tokenizer_refreshes_frequencies_for_new_tokens():
    a = ord("a") + BYTE_OFFSET
    merged_a = BASE_SIZE
    four_a = BASE_SIZE + 1
    five_a = BASE_SIZE + 2
    tokenizer = train(["aaaaa", "aaaa"], BASE_SIZE + 3, 1)
    assert tokenizer.merges == ((a, a), (merged_a, merged_a), (four_a, a))
    assert tokenizer.encode("aaaaa aaaa") == [five_a, ord(" ") + BYTE_OFFSET, four_a]


def test_l0_tokenizer_reload_preserves_ids_and_bytes(trained, tmp_path):
    saved, resaved = tmp_path / "tokenizer.json", tmp_path / "copy.json"
    trained.save(saved)
    restored = ByteBPE.load(saved)
    restored.save(resaved)
    assert restored.merges == trained.merges
    for text in ("", "<pad> 東京🥾", "aaa\n\t cafe\u0301"):
        assert restored.encode(text) == trained.encode(text)
    assert saved.read_bytes() == resaved.read_bytes()


def test_l0_tokenizer_rejects_invalid_merge_table():
    a = ord("a") + BYTE_OFFSET
    with pytest.raises(ValueError, match="invalid merge operands"):
        ByteBPE([(BASE_SIZE, a)])
    with pytest.raises(ValueError, match="duplicate merge token"):
        ByteBPE([(a, a), (a, a)])


def test_l0_tokenizer_refuses_eval_path_before_read(tmp_path, monkeypatch):
    evaluation = tmp_path / "evaluation" / "test" / "documents.jsonl"
    evaluation.parent.mkdir(parents=True)
    evaluation.touch()
    train_alias = tmp_path / "train" / "documents.jsonl"
    train_alias.parent.mkdir()
    train_alias.symlink_to(evaluation)

    def reject_read(_):
        pytest.fail("evaluation path was opened")

    monkeypatch.setattr(Path, "read_bytes", reject_read)
    with pytest.raises(ValueError, match="expected the train/documents.jsonl path"):
        training_input.read_approved_training_input(evaluation)
    with pytest.raises(ValueError, match="expected the train/documents.jsonl path"):
        training_input.read_approved_training_input(train_alias)


def _write_rows(path, *rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _document(document_id, text, split):
    return {
        "document_id": document_id,
        "split": split,
        "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "text": text,
    }


@pytest.fixture
def approved_train(tmp_path, monkeypatch):
    train_path = tmp_path / "train" / "documents.jsonl"
    train_path.parent.mkdir()
    train_row = _document("train-1", "approved story", "train")
    test_row = _document("test-1", "held-out story", "test")
    _write_rows(train_path, train_row)
    manifest = tmp_path / "manifest.jsonl"
    _write_rows(manifest, *({key: row[key] for key in (
        "document_id", "split", "content_sha256",
    )} for row in (train_row, test_row)))
    monkeypatch.setattr(training_input, "APPROVED_MANIFEST_SHA256", hashlib.sha256(manifest.read_bytes()).hexdigest())
    monkeypatch.setattr(training_input, "APPROVED_TRAIN_SHA256", hashlib.sha256(train_path.read_bytes()).hexdigest())
    return train_path


def test_l0_tokenizer_rejects_non_train_rows_and_changed_text(approved_train, monkeypatch):
    # Pin these malformed fixture bytes to exercise row validation after digest checking.
    for row, expected in (
        (_document("train-1", "approved story", "test"), "expected train split"),
        ({**_document("train-1", "approved story", "train"), "text": "edited"}, "text SHA-256 differs"),
    ):
        _write_rows(approved_train, row)
        monkeypatch.setattr(
            training_input, "APPROVED_TRAIN_SHA256", hashlib.sha256(approved_train.read_bytes()).hexdigest(),
        )
        with pytest.raises(ValueError, match=expected):
            training_input.read_approved_training_input(approved_train)


@pytest.fixture
def cli_output(tmp_path, approved_train, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"vocab_size": BASE_SIZE + 1, "min_pair_frequency": 1}))
    output = tmp_path / "tokenizer.json"
    monkeypatch.setattr(sys, "argv", [
        "minilm.tokenizer", "--config", str(config), "--train", str(approved_train), "--output", str(output),
    ])
    return output


@pytest.fixture
def forbid_learning(monkeypatch):
    def unexpected_training(*args, **kwargs):
        pytest.fail("training started on unapproved input")

    monkeypatch.setattr(tokenizer, "train", unexpected_training)


def test_l0_train_provenance_accepts_approved_train(approved_train, cli_output, capsys):
    tokenizer.main()
    report = json.loads(capsys.readouterr().out)
    assert report["train_documents"] == 1
    assert report["manifest_sha256"] == hashlib.sha256(
        (approved_train.parent.parent / "manifest.jsonl").read_bytes(),
    ).hexdigest()
    assert report["train_sha256"] == hashlib.sha256(approved_train.read_bytes()).hexdigest()
    result = ByteBPE.load(cli_output)
    assert result.decode(result.encode("approved story")) == "approved story"


def test_l0_train_provenance_rejects_eval_mislabeled_as_train(approved_train, cli_output, forbid_learning):
    _write_rows(approved_train, _document("test-1", "held-out story", "train"))
    with pytest.raises(ValueError, match="train SHA-256 differs from approved input"):
        tokenizer.main()
    assert not cli_output.exists()


def test_l0_train_provenance_rejects_modified_train(approved_train, cli_output, forbid_learning):
    _write_rows(approved_train, _document("train-1", "edited story", "train"))
    with pytest.raises(ValueError, match="train SHA-256 differs from approved input"):
        tokenizer.main()
    assert not cli_output.exists()


def test_l0_train_provenance_rejects_modified_manifest(approved_train, cli_output, forbid_learning):
    manifest = approved_train.parent.parent / "manifest.jsonl"
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="manifest SHA-256 differs from approved input"):
        tokenizer.main()
    assert not cli_output.exists()


def test_l0_train_provenance_trains_from_verified_snapshot(approved_train, cli_output, monkeypatch):
    reads = 0
    original_read = Path.read_bytes
    actual_train = tokenizer.train

    def replace_after_read(path):
        nonlocal reads
        payload = original_read(path)
        if path == approved_train:
            reads += 1
            _write_rows(path, _document("test-1", "held-out story", "train"))
        return payload

    def verify_training_input(texts, *args):
        assert texts == ("approved story",)
        return actual_train(texts, *args)

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    monkeypatch.setattr(tokenizer, "train", verify_training_input)
    tokenizer.main()
    assert reads == 1
    assert cli_output.is_file()
