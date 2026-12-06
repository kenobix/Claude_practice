"""Scaffold for an inverted index with BM25 and deterministic Top-k."""
def terms(text):
    return text.casefold().split()


class Index:
    def __init__(self, documents):
        """Store lengths and postings of the form {term: {doc_id: count}}."""
        raise NotImplementedError("TODO: construct postings and document lengths")

    def search(self, query, k):
        """Return a list of (doc_id, score) sorted by score and then doc_id."""
        raise NotImplementedError("TODO: score only matching documents and select Top-k")
