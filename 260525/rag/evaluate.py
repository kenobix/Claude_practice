"""Compare retrieval with frozen relevance judgments and fixed vectors."""
import argparse
import json
from pathlib import Path
import resource
from statistics import median, fmean
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .documents import Chunk, chunks_from
from .search import MODES, Search, build, hash_embedding, HASH_EMBEDDING

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "retrieval.json"


def ranked_metrics(ranked: list[str], relevant: set[str]) -> tuple[float, float]:
    ranks = [rank for rank, identifier in enumerate(ranked, 1) if identifier in relevant]
    return len(set(ranked) & relevant) / len(relevant), 1 / ranks[0] if ranks else 0.0


def measure(mode: str, embedding: str, strategy: str, k: int, repeats: int) -> dict:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    documents, queries = fixture["documents"], fixture["queries"]

    with TemporaryDirectory() as directory:
        db = Path(directory) / "index"
        embed = hash_embedding
        embedding_id = HASH_EMBEDDING
        if embedding == "fixed":
            chunks = [Chunk(key, key, None, 1, doc["text"]) for key, doc in documents.items()]
            vectors = {doc["text"]: doc["vector"] for doc in documents.values()}
            vectors.update((query["question"], query["vector"]) for query in queries)
            embed = vectors.__getitem__
            embedding_id = "fixture-v1"
        else:
            corpus = Path(directory) / "corpus"
            corpus.mkdir()
            for key, doc in documents.items():
                (corpus / f"{key}.txt").write_text(doc["text"], encoding="utf-8")
            chunks = list(chunks_from(corpus, 44, 10, strategy))

        build(db, chunks, embed, embedding_id)
        search = Search(db, embed, embedding_id)
        rows = []
        timings = []
        for query in queries:
            args = (query["question"], mode, k)
            hits = search.search(*args)  # warm-up and relevance run
            ids = [Path(hit.source).stem for hit in hits]
            row = {"question": query["question"], "ranked": ids}
            if query["relevant"]:
                row["recall"], row["rr"] = ranked_metrics(ids, set(query["relevant"]))
            else:
                row["no_answer"] = not hits
            rows.append(row)
            for _ in range(repeats):
                start = perf_counter_ns()
                search.search(*args)
                timings.append((perf_counter_ns() - start) / 1_000_000)

        scored = [row for row in rows if "recall" in row]
        return {
            "mode": mode, "embedding": embedding, "strategy": strategy if embedding == "hash" else None,
            "k": k, "chunks": len(chunks), "timed_searches": len(timings),
            "recall": fmean(row["recall"] for row in scored),
            "mrr": fmean(row["rr"] for row in scored),
            "median_ms": median(timings), "p95_ms": sorted(timings)[(95 * len(timings) - 1) // 100],
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "queries": rows,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--embedding", choices=["fixed", "hash"], default="fixed")
    parser.add_argument("--strategy", choices=["fixed", "recursive"], default="recursive")
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=100)
    args = parser.parse_args()
    if args.k < 1 or args.repeats < 1:
        parser.error("k and repeats must be positive")
    print(json.dumps(measure(args.mode, args.embedding, args.strategy, args.k, args.repeats),
                     ensure_ascii=False, indent=2))
