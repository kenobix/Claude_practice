"""Train and use deterministic UTF-8 byte-level BPE."""

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
import heapq
import json
import os
from pathlib import Path
import re
import tempfile
from time import perf_counter

from minilm.data import SPLIT_PATHS, json_line, sha256


SPECIAL_IDS = {"<pad>": 0, "<bos>": 1, "<eos>": 2}
BYTE_OFFSET = len(SPECIAL_IDS)
BASE_SIZE = BYTE_OFFSET + 256
PIECE_PATTERN = r"[\x09-\x0d\x20]+|[^\x09-\x0d\x20]+"
PIECES = re.compile(PIECE_PATTERN)
FORMAT_VERSION = 1
Pair = tuple[int, int]


def pieces(text: str) -> Iterator[bytes]:
    for match in PIECES.finditer(text):
        yield match.group().encode("utf-8")


def merge_pair(tokens: list[int], pair: Pair, replacement: int) -> list[int]:
    merged = []
    index = 0
    while index < len(tokens):
        current = tokens[index]
        if current == pair[0] and index + 1 < len(tokens) and tokens[index + 1] == pair[1]:
            merged.append(replacement)
            index += 2
        else:
            merged.append(current)
            index += 1
    return merged


def adjacent_pairs(tokens: list[int]) -> Counter[Pair]:
    return Counter(zip(tokens, tokens[1:]))


class ByteBPE:
    def __init__(self, merges: Iterable[Pair]) -> None:
        self.merges = tuple(merges)
        vocabulary = [bytes([value]) for value in range(256)]
        ranks = {}
        seen = set(vocabulary)
        for new_id, pair in enumerate(self.merges, BASE_SIZE):
            left, right = pair
            if any(type(token_id) is not int or not BYTE_OFFSET <= token_id < new_id for token_id in pair):
                raise ValueError(f"invalid merge operands at ID {new_id}: {pair}")
            value = vocabulary[left - BYTE_OFFSET] + vocabulary[right - BYTE_OFFSET]
            if value in seen:
                raise ValueError(f"duplicate merge token at ID {new_id}")
            seen.add(value)
            vocabulary.append(value)
            ranks[pair] = new_id
        self.byte_vocabulary = tuple(vocabulary)
        self._ranks = ranks

    @property
    def vocab_size(self) -> int:
        return BYTE_OFFSET + len(self.byte_vocabulary)

    def encode(self, text: str) -> list[int]:
        output = []
        unmergeable = self.vocab_size
        for piece in pieces(text):
            tokens = [value + BYTE_OFFSET for value in piece]
            while len(tokens) > 1:
                next_id = min(
                    self._ranks.get(pair, unmergeable) for pair in zip(tokens, tokens[1:])
                )
                if next_id == unmergeable:
                    break
                tokens = merge_pair(tokens, self.merges[next_id - BASE_SIZE], next_id)
            output.extend(tokens)
        return output

    def decode(self, ids: Iterable[int]) -> str:
        values = []
        for token_id in ids:
            if type(token_id) is not int or not BYTE_OFFSET <= token_id < self.vocab_size:
                raise ValueError(f"ID {token_id!r} is not a text token")
            values.append(self.byte_vocabulary[token_id - BYTE_OFFSET])
        return b"".join(values).decode("utf-8")

    def save(self, path: Path) -> None:
        payload = json_line({
            "format_version": FORMAT_VERSION,
            "piece_pattern": PIECE_PATTERN,
            "special_ids": SPECIAL_IDS,
            "merges": self.merges,
        })
        with tempfile.TemporaryDirectory(prefix=".minilm-tokenizer-", dir=path.parent) as scratch:
            staged = Path(scratch) / "tokenizer.json"
            staged.write_bytes(payload)
            os.replace(staged, path)

    @classmethod
    def load(cls, path: Path) -> "ByteBPE":
        payload = json.loads(path.read_bytes())
        if (
            payload["format_version"] != FORMAT_VERSION
            or payload["piece_pattern"] != PIECE_PATTERN
            or payload["special_ids"] != SPECIAL_IDS
        ):
            raise ValueError("incompatible tokenizer format")
        return cls(tuple(pair) for pair in payload["merges"])


def train(texts: Iterable[str], vocab_size: int, min_pair_frequency: int = 2) -> ByteBPE:
    if type(vocab_size) is not int or vocab_size < BASE_SIZE:
        raise ValueError(f"vocab_size must be an integer of at least {BASE_SIZE}")
    if type(min_pair_frequency) is not int or min_pair_frequency < 1:
        raise ValueError("min_pair_frequency must be a positive integer")

    frequencies = Counter(piece for text in texts for piece in pieces(text))
    if not frequencies:
        raise ValueError("training input has no UTF-8 bytes")
    words = [[value + BYTE_OFFSET for value in word] for word in frequencies]
    pair_counts: Counter[Pair] = Counter()
    positions: dict[Pair, set[int]] = defaultdict(set)
    weights = list(frequencies.values())
    for index, (tokens, weight) in enumerate(zip(words, weights, strict=True)):
        for pair, count in adjacent_pairs(tokens).items():
            pair_counts[pair] += count * weight
            positions[pair].add(index)

    # Descending frequency, then ascending pair of token IDs resolves all ties.
    heap = [(-count, pair) for pair, count in pair_counts.items() if count >= min_pair_frequency]
    heapq.heapify(heap)
    vocabulary = [bytes([value]) for value in range(256)]
    seen = set(vocabulary)
    merges = []
    while heap and BASE_SIZE + len(merges) < vocab_size:
        negative_count, pair = heapq.heappop(heap)
        if -negative_count != pair_counts[pair]:
            continue
        value = vocabulary[pair[0] - BYTE_OFFSET] + vocabulary[pair[1] - BYTE_OFFSET]
        if value in seen:
            continue

        new_id = BASE_SIZE + len(merges)
        merges.append(pair)
        vocabulary.append(value)
        seen.add(value)

        changed: set[Pair] = set()
        for index in tuple(positions[pair]):
            previous = adjacent_pairs(words[index])
            words[index] = merge_pair(words[index], pair, new_id)
            current = adjacent_pairs(words[index])
            for affected in previous.keys() | current.keys():
                difference = current[affected] - previous[affected]
                if difference == 0:
                    continue
                pair_counts[affected] += difference * weights[index]
                changed.add(affected)
                if current[affected] == 0:
                    positions[affected].discard(index)
                else:
                    positions[affected].add(index)

        for affected in changed:
            count = pair_counts[affected]
            if count >= min_pair_frequency:
                heapq.heappush(heap, (-count, affected))

    return ByteBPE(merges)


def read_train_file(path: Path) -> tuple[list[str], str]:
    path = path.resolve(strict=True)
    train_suffix = SPLIT_PATHS["train"].parts
    if path.parts[-len(train_suffix):] != train_suffix:
        raise ValueError("expected the train/documents.jsonl path")
    payload = path.read_bytes()
    texts = []
    document_ids = set()
    for line_number, line in enumerate(payload.splitlines(), 1):
        row = json.loads(line)
        if row.get("split") != "train":
            raise ValueError(f"line {line_number}: expected train split")
        text = row["text"]
        if sha256(text.encode("utf-8")) != row.get("content_sha256"):
            raise ValueError(f"line {line_number}: text SHA-256 differs")
        if row["document_id"] in document_ids:
            raise ValueError(f"line {line_number}: duplicate document ID")
        document_ids.add(row["document_id"])
        texts.append(text)
    return texts, sha256(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-reference", action="store_true")
    args = parser.parse_args()

    config = json.loads(args.config.read_bytes())
    texts, train_sha256 = read_train_file(args.train)
    started = perf_counter()
    tokenizer = train(texts, config["vocab_size"], config["min_pair_frequency"])
    train_seconds = perf_counter() - started
    with tempfile.TemporaryDirectory(prefix=".minilm-verified-", dir=args.output.parent) as scratch:
        staged = Path(scratch) / "tokenizer.json"
        tokenizer.save(staged)
        reloaded = ByteBPE.load(staged)
        if reloaded.merges != tokenizer.merges:
            raise ValueError("saved tokenizer changed the merge table")

        report = {
            "train_documents": len(texts),
            "train_sha256": train_sha256,
            "tokenizer_sha256": sha256(staged.read_bytes()),
            "vocab_size": tokenizer.vocab_size,
            "train_seconds": train_seconds,
        }
        if args.compare_reference:
            from minilm.tokenizer_reference import compare

            report.update(compare(
                tokenizer, reloaded, texts, config["vocab_size"], config["min_pair_frequency"],
            ))
        os.replace(staged, args.output)
    print(json_line(report).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
