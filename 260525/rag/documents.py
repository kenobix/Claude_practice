from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from pypdf.errors import PyPdfError

EXTENSIONS = {".txt", ".md", ".pdf"}


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    page: int | None
    ordinal: int
    text: str


def pages(path: Path) -> Iterator[tuple[int | None, str]]:
    if path.suffix.lower() != ".pdf":
        yield None, path.read_text(encoding="utf-8-sig")
        return
    has_text = False
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise ValueError(f"暗号化されたPDF: {path.name}")
            for number, page in enumerate(reader.pages, 1):
                text = page.extract_text().strip()
                if text:
                    has_text = True
                    yield number, text
    except PyPdfError as exc:
        raise ValueError(f"PDFを読み込めません: {path.name}") from exc
    if not has_text:
        raise ValueError(f"テキストを抽出できないPDF（OCR対象外）: {path.name}")


def chunks_from(directory: Path, size: int = 500, overlap: int = 50,
                strategy: str = "recursive") -> Iterator[Chunk]:
    if not directory.is_dir():
        raise ValueError(f"文書ディレクトリが見つかりません: {directory}")
    if not 0 <= overlap < size <= 4000:
        raise ValueError("0 <= overlap < size <= 4000 を指定してください")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap,
        separators=["\n\n", "\n", "。", ". ", " ", ""],
    )
    for path in document_paths(directory):
        source = path.relative_to(directory).as_posix()
        for page, text in pages(path):
            parts: Iterable[str] = (
                splitter.split_text(text) if strategy == "recursive"
                else fixed_chunks(text, size, overlap)
            )
            for ordinal, part in enumerate(parts, 1):
                identifier = sha256(f"{source}\0{page}\0{ordinal}".encode()).hexdigest()
                yield Chunk(identifier, source, page, ordinal, part)


def document_paths(directory: Path) -> Iterator[Path]:
    def raise_walk_error(error: OSError) -> None:
        raise error

    for root, directories, filenames in directory.walk(on_error=raise_walk_error):
        directories[:] = sorted(name for name in directories if not name.startswith("."))
        for name in sorted(filenames):
            path = root / name
            if (not name.startswith(".") and path.suffix.lower() in EXTENSIONS
                    and not path.is_symlink() and path.is_file()):
                yield path


def fixed_chunks(text: str, size: int, overlap: int) -> Iterator[str]:
    for start in range(0, len(text), size - overlap):
        chunk = text[start:start + size].strip()
        if chunk:
            yield chunk
        if start + size >= len(text):
            break
