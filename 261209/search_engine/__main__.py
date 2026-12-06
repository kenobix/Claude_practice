"""Search a UTF-8 JSON Lines corpus from the command line."""

import argparse
from collections.abc import Iterable, Iterator
import json
from pathlib import Path

from .index import Index


def unique_object(fields):
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("duplicate object key")
    return result


def corpus(lines: Iterable[str]) -> Iterator[tuple[str, str]]:
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            document = json.loads(line, object_pairs_hook=unique_object)
        except ValueError as error:
            raise ValueError(f"line {line_number}: {error}") from error
        if not isinstance(document, dict) or document.keys() != {"id", "text"}:
            raise ValueError(f"line {line_number}: expected an object with id and text")
        yield document["id"], document["text"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("query")
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()
    try:
        with args.corpus.open(encoding="utf-8") as stream:
            index = Index(corpus(stream))
        results = index.search(args.query, args.top_k)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps([{"id": document_id, "score": score} for document_id, score in results]))


if __name__ == "__main__":
    main()
