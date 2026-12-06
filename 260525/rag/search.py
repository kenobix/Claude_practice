from collections.abc import Callable, Iterable
from hashlib import blake2b
from importlib.util import module_from_spec, spec_from_file_location
from itertools import batched
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

import chromadb
from chromadb.config import Settings

from .documents import Chunk

DEFAULT_INDEX = Path(__file__).resolve().parents[1] / "data" / "rag-index"
Embed = Callable[[str], list[float]]
HASH_EMBEDDING = "hashed-tokens-512-v1"
COLLECTION = "chunks"

# Import the accepted BM25 implementation without changing its supported tokenizer.
bm25_path = Path(__file__).resolve().parents[2] / "261209" / "search_engine" / "index.py"
spec = spec_from_file_location("rag_bm25", bm25_path)
bm25 = module_from_spec(spec)
spec.loader.exec_module(bm25)

CJK = re.compile(r"[\u3041-\u30ff\u3400-\u9fff]+")
WORDS = re.compile(r"[\u3041-\u30ff\u3400-\u9fff]+|[^\W\u3041-\u30ff\u3400-\u9fff]+")
MODES = ("bm25", "vector", "hybrid")


def tokens(text: str) -> Iterable[str]:
    for word in WORDS.findall(unicodedata.normalize("NFKC", text).casefold()):
        if CJK.fullmatch(word):
            yield from word
            yield from (word[i:i + 2] for i in range(len(word) - 1))
        else:
            yield word


def hash_embedding(text: str) -> list[float]:
    vector = [0.0] * 512
    for token in tokens(text):
        digest = blake2b(token.encode(), digest_size=4).digest()
        vector[int.from_bytes(digest, "little") % len(vector)] += 1.0
    return vector


def client(directory: Path):
    return chromadb.PersistentClient(
        path=str(directory.resolve()), settings=Settings(anonymized_telemetry=False),
    )


def build(root: Path, chunks: Iterable[Chunk], embed: Embed = hash_embedding,
          embedding_id: str = HASH_EMBEDDING) -> str:
    """Publish a complete snapshot; a failed build leaves the active snapshot in place."""
    name = uuid4().hex
    directory = root / name
    directory.mkdir(parents=True)
    db = client(directory)
    collection = db.create_collection(
        COLLECTION, embedding_function=None, metadata={"embedding_id": embedding_id},
        configuration={"hnsw": {"space": "cosine"}},
    )
    for batch in batched(chunks, min(256, db.get_max_batch_size())):
        collection.add(
            ids=[chunk.id for chunk in batch],
            documents=[chunk.text for chunk in batch],
            embeddings=[embed(chunk.text) for chunk in batch],
            metadatas=[
                {"source": chunk.source, "page": chunk.page or 0, "ordinal": chunk.ordinal}
                for chunk in batch
            ],
        )
    pending = root / f".{name}.current"
    pending.write_text(f"{name}\n", encoding="ascii")
    pending.replace(root / "CURRENT")
    return name


class Search:
    def __init__(self, root: Path, embed: Embed = hash_embedding,
                 embedding_id: str = HASH_EMBEDDING) -> None:
        name = (root / "CURRENT").read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{32}", name) or not (root / name / "chroma.sqlite3").is_file():
            raise ValueError("有効なインデックスが見つかりません")
        self.collection = client(root / name).get_collection(COLLECTION, embedding_function=None)
        if self.collection.metadata["embedding_id"] != embedding_id:
            raise ValueError("インデックスとベクトル化方式が一致しません")
        self.embed = embed
        self.count = self.collection.count()
        self.chunks = {}
        for offset in range(0, self.count, 256):
            records = self.collection.get(
                limit=256, offset=offset, include=["documents", "metadatas"],
            )
            for identifier, text, meta in zip(
                records["ids"], records["documents"], records["metadatas"], strict=True,
            ):
                self.chunks[identifier] = Chunk(
                    identifier, meta["source"], meta["page"] or None, meta["ordinal"], text,
                )
        self.bm25 = bm25.Index(
            (chunk.id, " ".join(tokens(chunk.text))) for chunk in self.chunks.values()
        )

    def vector_search(self, question: str, limit: int) -> list[str]:
        vector = self.embed(question)
        if not any(vector):
            return []
        results = self.collection.query(
            query_embeddings=[vector], n_results=min(limit, self.count),
            include=["distances"],
        )
        pairs = zip(results["ids"][0], results["distances"][0], strict=True)
        return [identifier for identifier, distance in sorted(pairs, key=lambda row: (row[1], row[0]))
                if distance < 1.0]

    def search(self, question: str, mode: str, k: int) -> list[Chunk]:
        if mode not in MODES or type(k) is not int or k < 1:
            raise ValueError("有効な検索方式と正の k を指定してください")
        if not self.count or not question.strip():
            return []
        limit = max(20, 4 * k) if mode == "hybrid" else k
        lexical = []
        vector = []
        if mode != "vector":
            lexical = [identifier for identifier, _ in self.bm25.search(" ".join(tokens(question)), limit)]
        if mode != "bm25":
            vector = self.vector_search(question, limit)
        identifiers = fuse(lexical, vector) if mode == "hybrid" else lexical or vector
        return [self.chunks[identifier] for identifier in identifiers[:k]]


def fuse(*rankings: list[str]) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, identifier in enumerate(ranking, 1):
            scores[identifier] = scores.get(identifier, 0.0) + 1 / (60 + rank)
    return sorted(scores, key=lambda identifier: (-scores[identifier], identifier))
