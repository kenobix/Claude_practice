"""Create and split the approved local corpus."""

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unicodedata

from minilm.synthetic import (
    MAX_DOCUMENT_BYTES, SOURCE, SOURCE_VERSION, USAGE, Document, generate_documents,
)


SPLIT_PATHS = {
    "train": Path("train/documents.jsonl"),
    "validation": Path("evaluation/validation/documents.jsonl"),
    "test": Path("evaluation/test/documents.jsonl"),
}
NORMALIZATION = "NFC; CRLF and CR to LF"
DEDUPE_NORMALIZATION = "NFKC; casefold; collapse whitespace"
SHINGLE_WIDTH = 5
NEAR_NUMERATOR = 4
NEAR_DENOMINATOR = 5


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def json_line(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def dedupe_key(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def shingles(text: str) -> set[str]:
    return {text[index:index + SHINGLE_WIDTH] for index in range(len(text) - SHINGLE_WIDTH + 1)}


def near_pairs(all_shingles: Iterable[set[str]]) -> Iterator[tuple[int, int]]:
    """Filter by shared prefixes, then compare full sets with integer Jaccard."""
    rows = list(all_shingles)
    frequency = Counter(gram for row in rows for gram in row)
    postings: dict[str, list[int]] = defaultdict(list)

    for index, row in enumerate(rows):
        size = len(row)
        if not size:
            continue
        min_overlap = (NEAR_NUMERATOR * size + NEAR_DENOMINATOR - 1) // NEAR_DENOMINATOR
        # Any qualifying pair overlaps by at least min_overlap for each row.
        # The first common gram in the global ordering must be in both prefixes.
        prefix = sorted(row, key=lambda gram: (frequency[gram], gram))[:size - min_overlap + 1]
        candidates = {other for gram in prefix for other in postings[gram]}
        for other in sorted(candidates):
            previous = rows[other]
            if min(size, len(previous)) * NEAR_DENOMINATOR < max(size, len(previous)) * NEAR_NUMERATOR:
                continue
            overlap = len(row & previous)
            union = size + len(previous) - overlap
            if overlap * NEAR_DENOMINATOR >= union * NEAR_NUMERATOR:
                yield other, index
        for gram in prefix:
            postings[gram].append(index)


def group_documents(
    documents: list[Document], keys: list[str]
) -> tuple[list[str], dict[str, int]]:
    parents = list(range(len(documents)))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(left: int, right: int) -> None:
        left, right = sorted((root(left), root(right)))
        parents[right] = left

    by_origin: dict[str, int] = {}
    by_key: dict[str, int] = {}
    exact_links = origin_links = near_links = 0
    for index, (document, key) in enumerate(zip(documents, keys, strict=True)):
        previous = by_origin.setdefault(document.origin_id, index)
        if previous != index:
            union(previous, index)
            origin_links += 1
        previous = by_key.setdefault(key, index)
        if previous != index:
            union(previous, index)
            exact_links += 1

    # One representative per exact key suffices. All members already share a group.
    representatives = list(by_key.values())
    for left, right in near_pairs(shingles(keys[index]) for index in representatives):
        union(representatives[left], representatives[right])
        near_links += 1
    groups = [documents[root(index)].document_id for index in range(len(documents))]
    return groups, {
        "distinct_exact_keys": len(representatives),
        "exact_links": exact_links,
        "near_links": near_links,
        "origin_links": origin_links,
    }


def assign_split(group: str, seed: int) -> str:
    digest = hashlib.sha256(f"{seed}:{group}".encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    if bucket < 80:
        return "train"
    if bucket < 90:
        return "validation"
    return "test"


def split_documents(
    documents: Iterable[Document], seed: int
) -> tuple[list[dict], dict[str, int]]:
    ordered = sorted(documents, key=lambda doc: doc.document_id)
    if not ordered:
        raise ValueError("no documents")
    if len({doc.document_id for doc in ordered}) != len(ordered):
        raise ValueError("duplicate document ID")

    texts = [normalize(doc.text) for doc in ordered]
    keys = [dedupe_key(text) for text in texts]
    if any(not key for key in keys):
        raise ValueError("empty normalized document")
    raw_payloads = [doc.text.encode("utf-8") for doc in ordered]
    if any(len(raw) > MAX_DOCUMENT_BYTES for raw in raw_payloads):
        raise ValueError(f"document exceeds {MAX_DOCUMENT_BYTES} UTF-8 bytes")

    groups, stats = group_documents(ordered, keys)
    records = []
    for document, text, raw, key, group in zip(ordered, texts, raw_payloads, keys, groups, strict=True):
        records.append({
            "document_id": document.document_id,
            "origin_id": document.origin_id,
            "source": SOURCE,
            "source_version": SOURCE_VERSION,
            "usage": USAGE,
            "normalization": NORMALIZATION,
            "raw_sha256": sha256(raw),
            "content_sha256": sha256(text.encode("utf-8")),
            "dedupe_sha256": sha256(key.encode("utf-8")),
            "duplicate_group": group,
            "split": assign_split(group, seed),
            "text": text,
        })
    return records, stats


def write_dataset(output: Path, rows: list[dict], stats: dict[str, int]) -> dict:
    if output.exists():
        raise FileExistsError(output)
    counts = Counter(row["split"] for row in rows)
    if set(counts) != SPLIT_PATHS.keys():
        raise ValueError(f"every split must be populated, found {dict(counts)}")
    group_splits = {}
    for row in rows:
        group, split = row["duplicate_group"], row["split"]
        if group_splits.setdefault(group, split) != split:
            raise ValueError(f"duplicate group {group!r} crosses splits")

    with tempfile.TemporaryDirectory(prefix=".minilm-data-", dir=output.parent) as scratch:
        staged = Path(scratch) / "dataset"
        staged.mkdir(mode=0o700)
        manifest = staged / "manifest.jsonl"
        with manifest.open("wb") as out:
            for row in rows:
                out.write(json_line({key: value for key, value in row.items() if key != "text"}))

        hashes = {manifest.name: sha256(manifest.read_bytes())}
        for split, relative in SPLIT_PATHS.items():
            path = staged / relative
            path.parent.mkdir(mode=0o700, parents=True)
            with path.open("wb") as out:
                for row in rows:
                    if row["split"] == split:
                        out.write(json_line({key: row[key] for key in (
                            "document_id", "split", "content_sha256", "text",
                        )}))
            hashes[relative.as_posix()] = sha256(path.read_bytes())
        report = {
            **stats,
            "counts": dict(counts),
            "duplicate_groups": len(group_splits),
            "normalization": NORMALIZATION,
            "dedupe_normalization": DEDUPE_NORMALIZATION,
            "near_match": {"character_shingle_width": SHINGLE_WIDTH, "threshold": "4/5"},
            "unicode_version": unicodedata.unidata_version,
            "sha256": hashes,
        }
        (staged / "summary.json").write_bytes(json_line(report))
        os.rename(staged, output)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--seed-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    config = json.loads(args.config.read_bytes())
    seeds = json.loads(args.seed_file.read_bytes())
    documents = generate_documents(
        int(seeds["corpus"], 16), config["document_count"], config["variant_every"],
    )
    rows, stats = split_documents(documents, int(seeds["split"], 16))
    report = write_dataset(args.output, rows, stats)
    print(json_line(report).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
