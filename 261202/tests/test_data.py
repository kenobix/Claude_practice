import hashlib
from fractions import Fraction
from itertools import combinations
import json
from random import Random

import pytest

from minilm.data import SPLIT_PATHS, near_pairs, split_documents, write_dataset
from minilm.synthetic import Document, generate_documents


def test_l0_data_repro_fixed_generation_and_order(tmp_path):
    documents = generate_documents(seed=73, count=100, variant_every=10)
    reversed_input = list(reversed(generate_documents(seed=73, count=100, variant_every=10)))
    first, first_stats = split_documents(documents, seed=38)
    repeat, repeat_stats = split_documents(reversed_input, seed=38)
    first_path, repeat_path = tmp_path / "first", tmp_path / "repeat"

    assert first == repeat
    assert first_stats == repeat_stats
    assert write_dataset(first_path, first, first_stats) == write_dataset(repeat_path, repeat, repeat_stats)
    for name in ("summary.json", "manifest.jsonl", *SPLIT_PATHS.values()):
        assert (first_path / name).read_bytes() == (repeat_path / name).read_bytes()

    manifest = [json.loads(line) for line in (first_path / "manifest.jsonl").read_text().splitlines()]
    assert len(manifest) == 110
    assert all("text" not in row for row in manifest)
    for split, relative in SPLIT_PATHS.items():
        rows = [json.loads(line) for line in (first_path / relative).read_text().splitlines()]
        assert rows and {row["split"] for row in rows} == {split}
        assert {row["document_id"] for row in rows} == {
            row["document_id"] for row in manifest if row["split"] == split
        }

    with pytest.raises(FileExistsError):
        write_dataset(first_path, first, first_stats)
    assert (first_path / "manifest.jsonl").read_bytes() == (repeat_path / "manifest.jsonl").read_bytes()


def test_l0_data_group_exact_near_and_provenance():
    original = "Café\nThe quick brown fox jumps over the old garden fence by the river."
    raw = original.replace("é", "e\u0301").replace("\n", "\r\n")
    exact = original.upper().replace("QUICK", "ＱＵＩＣＫ").replace("\n", "   ")
    near = original.replace("old", "red")
    documents = [
        Document("a", "a", raw),
        Document("b", "b", exact),
        Document("c", "c", near),
        Document("derived", "a", "The bell is inside the small box."),
        Document("unrelated", "unrelated", "An umbrella hung above her dusty coat."),
    ]

    rows, stats = split_documents(reversed(documents), seed=6)
    by_id = {row["document_id"]: row for row in rows}
    assert by_id["a"]["text"] == original
    assert by_id["a"]["raw_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert by_id["a"]["content_sha256"] == hashlib.sha256(original.encode()).hexdigest()
    assert by_id["a"]["dedupe_sha256"] == by_id["b"]["dedupe_sha256"]
    assert by_id["a"]["dedupe_sha256"] != by_id["c"]["dedupe_sha256"]
    assert {by_id[doc]["duplicate_group"] for doc in ("a", "b", "c", "derived")} == {"a"}
    assert len({by_id[doc]["split"] for doc in ("a", "b", "c", "derived")}) == 1
    assert by_id["unrelated"]["duplicate_group"] == "unrelated"
    assert stats == {"distinct_exact_keys": 4, "exact_links": 1, "near_links": 1, "origin_links": 1}


def test_l0_data_near_prefix_filter_matches_exhaustive_jaccard():
    rng = Random(25)
    groups = [set("abcde"), set("abcd"), set("abcdef"), set("abc"), set()]
    universe = list("abcdefghijklmnopqrst")
    groups.extend(set(rng.sample(universe, rng.randrange(1, 16))) for _ in range(100))
    groups.extend([set("abcdefg"), set("abcdefghi"), set(universe)])

    expected = {
        (left, right)
        for left, right in combinations(range(len(groups)), 2)
        if groups[left] and groups[right]
        and Fraction(len(groups[left] & groups[right]), len(groups[left] | groups[right])) >= Fraction(4, 5)
    }
    assert (0, 1) in expected  # The exact threshold is included.
    assert set(near_pairs(groups)) == expected


def test_l0_data_group_transitive_closure_keeps_one_split():
    # These nested sets have 17, 19, and 22 distinct character shingles.
    documents = [
        Document("a", "a", "0987654321abcdefghijk"),
        Document("b", "b", "0987654321abcdefghijklm"),
        Document("c", "c", "0987654321abcdefghijklmnop"),
    ]
    rows, stats = split_documents(documents, seed=33)
    assert stats["near_links"] == 2
    assert {row["duplicate_group"] for row in rows} == {"a"}
    assert len({row["split"] for row in rows}) == 1


@pytest.mark.parametrize(
    ("documents", "message"),
    [
        ([], "no documents"),
        ([Document("a", "a", "one"), Document("a", "a", "two")], "duplicate document ID"),
        ([Document("a", "a", " \u00a0\r\n")], "empty normalized document"),
        ([Document("a", "a", "é" * 512 + "x")], "exceeds 1024 UTF-8 bytes"),
    ],
)
def test_l0_data_reject_invalid_corpus(documents, message):
    with pytest.raises(ValueError, match=message):
        split_documents(documents, seed=0)


def test_l0_data_missing_split_does_not_create_output(tmp_path):
    rows, stats = split_documents([Document("a", "a", "é" * 512)], seed=0)
    out = tmp_path / "rejected"
    with pytest.raises(ValueError, match="every split must be populated"):
        write_dataset(out, rows, stats)
    assert not out.exists()


def test_l0_data_rejects_cross_split_group_on_write(tmp_path):
    rows, stats = split_documents(generate_documents(73, 100, 10), seed=38)
    group = rows[0]["duplicate_group"]
    next(row for row in rows if row["split"] != rows[0]["split"])["duplicate_group"] = group
    out = tmp_path / "rejected"
    with pytest.raises(ValueError, match="duplicate group .* crosses splits"):
        write_dataset(out, rows, stats)
    assert not out.exists()
