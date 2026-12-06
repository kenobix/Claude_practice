from collections import Counter, defaultdict
from heapq import nsmallest
from math import fsum, log

from kata import terms


class Index:
    def __init__(self, documents):
        self.lengths = {}
        self.postings = defaultdict(dict)
        for document_id, text in documents:
            counts = Counter(terms(text))
            self.lengths[document_id] = counts.total()
            for term, count in counts.items():
                self.postings[term][document_id] = count
        self.mean_length = sum(self.lengths.values()) / len(self.lengths) if self.lengths else 0

    def search(self, query, k):
        if k < 0:
            raise ValueError("k must be non-negative")
        if not self.mean_length:
            return []
        pieces = defaultdict(list)
        for term in sorted(set(terms(query))):
            posting = self.postings.get(term, {})
            if not posting:
                continue
            idf = log((len(self.lengths) + 1) / (len(posting) + 0.5))
            for document_id, count in posting.items():
                norm = 0.3 + 0.9 * self.lengths[document_id] / self.mean_length
                pieces[document_id].append(idf * 2.2 / (1 + norm / count))
        return nsmallest(k, ((key, fsum(values)) for key, values in pieces.items()),
                         key=lambda item: (-item[1], item[0]))
