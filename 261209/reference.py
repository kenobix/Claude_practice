"""Independent full scan used for correctness checks and the CPU baseline."""

from collections import Counter
from math import fsum, log


class FullScan:
    def __init__(self, documents):
        self.documents = []
        self.document_frequency = Counter()
        size = 0
        for doc_id, text in documents:
            words = text.casefold().split()
            counts = Counter(words)
            self.documents.append((doc_id, len(words), counts))
            self.document_frequency.update(counts.keys())
            size += len(words)
        self.mean_length = size / len(self.documents) if self.documents else 0.0

    def search(self, query, k):
        if not self.mean_length:
            return []
        idf = {term: log((len(self.documents) + 1) / (self.document_frequency[term] + 0.5))
               for term in sorted(set(query.casefold().split())) if term in self.document_frequency}
        scores = []
        for doc_id, length, counts in self.documents:
            matched = counts.keys() & idf.keys()
            if matched:
                normalization = 0.3 + 0.9 * (length / self.mean_length)
                score = fsum(idf[term] * 2.2 / (1 + normalization / counts[term]) for term in matched)
                scores.append((doc_id, score))
        return sorted(scores, key=lambda result: (-result[1], result[0]))[:k]
