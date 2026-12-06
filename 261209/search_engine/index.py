"""Build an inverted index and select the highest scoring documents."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from heapq import nsmallest
from math import fsum, log1p


class Index:
    def __init__(self, documents: Iterable[tuple[str, str]]) -> None:
        postings: dict[str, dict[str, int]] = defaultdict(dict)
        lengths: dict[str, int] = {}
        for document_id, text in documents:
            if not isinstance(document_id, str) or not document_id or not isinstance(text, str):
                raise ValueError("each document requires a nonempty string id and string text")
            if document_id in lengths:
                raise ValueError(f"duplicate document id: {document_id!r}")
            tokens = text.casefold().split()
            lengths[document_id] = len(tokens)
            for term, frequency in Counter(tokens).items():
                postings[term][document_id] = frequency

        self._postings = postings
        count = len(lengths)
        self._idf = {
            term: log1p((count - len(matches) + 0.5) / (len(matches) + 0.5))
            for term, matches in postings.items()
        }
        total_length = sum(lengths.values())
        self._normalization = {}
        if total_length:
            average = total_length / count
            self._normalization = {
                document_id: 1.2 * (0.25 + 0.75 * length / average)
                for document_id, length in lengths.items()
            }

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Return (id, score) pairs ranked by descending score and ascending id."""
        if type(k) is not int or k < 1:
            raise ValueError("k must be a positive integer")

        contributions: dict[str, list[float]] = defaultdict(list)
        for term in sorted(set(query.casefold().split())):
            if term not in self._postings:
                continue
            weight = self._idf[term] * 2.2
            for document_id, frequency in self._postings[term].items():
                score = weight * frequency / (frequency + self._normalization[document_id])
                contributions[document_id].append(score)

        totals = ((document_id, fsum(scores)) for document_id, scores in contributions.items())
        return nsmallest(k, totals, key=lambda match: (-match[1], match[0]))
