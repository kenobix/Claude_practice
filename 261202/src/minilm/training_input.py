"""Load the pinned L0 training input for tokenizer and model training."""

from dataclasses import dataclass
import json
from pathlib import Path

from minilm.data import SPLIT_PATHS, sha256


# Approved L0 snapshot recorded in work_log.md, independent of run configuration.
APPROVED_MANIFEST_SHA256 = "773e2904e9c6fe4d34e3512d284b643299d4843172344aeb6c29b8b9d01d3f61"
APPROVED_TRAIN_SHA256 = "b4ca2143363c61e3d72c67511187313c258bcd012a2129137cccb9306c5fb682"


@dataclass(frozen=True, slots=True)
class TrainingInput:
    texts: tuple[str, ...]
    manifest_sha256: str
    train_sha256: str


def read_approved_training_input(path: Path) -> TrainingInput:
    """Verify both file digests and parse the same train bytes that were hashed."""
    path = path.resolve(strict=True)
    train_suffix = SPLIT_PATHS["train"].parts
    if path.parts[-len(train_suffix):] != train_suffix:
        raise ValueError("expected the train/documents.jsonl path")

    manifest = path.parent.parent / "manifest.jsonl"
    manifest_sha256 = sha256(manifest.read_bytes())
    if manifest_sha256 != APPROVED_MANIFEST_SHA256:
        raise ValueError("manifest SHA-256 differs from approved input")

    payload = path.read_bytes()
    train_sha256 = sha256(payload)
    if train_sha256 != APPROVED_TRAIN_SHA256:
        raise ValueError("train SHA-256 differs from approved input")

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
    return TrainingInput(tuple(texts), manifest_sha256, train_sha256)
