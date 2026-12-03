import hashlib
import json
from pathlib import Path

import pytest

from minilm.tokenizer import BASE_SIZE, BYTE_OFFSET, SPECIAL_IDS, ByteBPE, read_train_file, train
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
        read_train_file(evaluation)
    with pytest.raises(ValueError, match="expected the train/documents.jsonl path"):
        read_train_file(train_alias)


def test_l0_tokenizer_rejects_non_train_rows_and_changed_text(tmp_path):
    path = tmp_path / "train" / "documents.jsonl"
    path.parent.mkdir()
    digest = hashlib.sha256(b"story").hexdigest()
    row = {"document_id": "x", "split": "train", "content_sha256": digest, "text": "story"}
    path.write_text(json.dumps(row) + "\n")
    texts, file_hash = read_train_file(path)
    assert texts == ["story"]
    assert file_hash == hashlib.sha256(path.read_bytes()).hexdigest()

    path.write_text(json.dumps({**row, "split": "test"}) + "\n")
    with pytest.raises(ValueError, match="expected train split"):
        read_train_file(path)

    path.write_text(json.dumps({**row, "text": "edited"}) + "\n")
    with pytest.raises(ValueError, match="text SHA-256 differs"):
        read_train_file(path)
