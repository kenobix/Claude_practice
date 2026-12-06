import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from rag.api import create_app
from rag.documents import Chunk, chunks_from, fixed_chunks
from rag.evaluate import measure, ranked_metrics
from rag.search import MODES, Search, build


def write_pdf(destination: Path) -> None:
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for line in ("Northern antenna", "", "Southern antenna"):
        page = writer.add_blank_page(300, 150)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 14 Tf 40 60 Td ({line}) Tj ET".encode())
        page.replace_contents(stream)
    writer.write(destination)


class RagTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        self.db = self.root / "db"
        self.textfile = self.corpus / "record.txt"
        self.textfile.write_text("The AX-901 receives radio signals. <b>literal markup</b>", encoding="utf-8")

    def test_chunks_respect_limits_and_overlap(self):
        self.assertEqual(list(fixed_chunks("ABCDEFGHIJ", 5, 2)), ["ABCDE", "DEFGH", "GHIJ"])
        self.assertEqual(list(fixed_chunks("ABCDE", 5, 2)), ["ABCDE"])
        for method in ("fixed", "recursive"):
            chunks = list(chunks_from(self.corpus, 15, 3, method))
            self.assertGreater(len(chunks), 1)
            self.assertTrue(all(len(chunk.text) <= 15 for chunk in chunks))
            self.assertEqual(len({c.id for c in chunks}), len(chunks))
        with self.assertRaises(ValueError):
            list(chunks_from(self.corpus, 15, 15))

    def test_pdf_same_name_in_subdirectory_and_page_provenance(self):
        (self.corpus / "manuals").mkdir()
        write_pdf(self.corpus / "manuals" / "record.pdf")
        write_pdf(self.corpus / "record.pdf")
        build(self.db, chunks_from(self.corpus))
        search = Search(self.db)
        matches = search.search("southern", "bm25", 5)
        self.assertEqual({chunk.source for chunk in matches}, {"record.pdf", "manuals/record.pdf"})
        self.assertEqual({chunk.page for chunk in matches}, {3})
        self.assertEqual(len({chunk.id for chunk in matches}), 2)

    def test_index_reloads_in_fresh_process_and_deleted_document_disappears(self):
        subprocess.run(
            [sys.executable, "-m", "rag", "--db", str(self.db), "index", str(self.corpus)],
            check=True, capture_output=True, timeout=30,
        )
        output = subprocess.check_output([
            sys.executable, "-c",
            "import json, sys; from pathlib import Path; from rag.search import Search; "
            "print(json.dumps([x.source for x in Search(Path(sys.argv[1])).search('signals', 'vector', 3)]))",
            str(self.db),
        ], timeout=30)
        self.assertEqual(json.loads(output), ["record.txt"])
        self.textfile.unlink()
        build(self.db, chunks_from(self.corpus))
        for mode in MODES:
            self.assertEqual(Search(self.db).search("signals", mode, 3), [])

    def test_failed_publish_retains_previous_generation(self):
        generation = build(self.db, chunks_from(self.corpus))
        previous = Search(self.db)
        (self.corpus / "z-corrupt.pdf").write_bytes(b"invalid PDF")
        with self.assertRaises(ValueError):
            build(self.db, chunks_from(self.corpus))
        self.assertEqual((self.db / "CURRENT").read_text().strip(), generation)
        self.assertEqual(Search(self.db).search("radio", "bm25", 3), previous.search("radio", "bm25", 3))
        (self.corpus / "z-corrupt.pdf").unlink()
        self.textfile.write_text("New instructions for optical fiber.", encoding="utf-8")
        build(self.db, chunks_from(self.corpus))
        self.assertEqual(Search(self.db).search("radio", "bm25", 3), [])
        self.assertTrue(previous.search("radio", "bm25", 3))

    def test_unreadable_directory_does_not_publish_an_incomplete_corpus(self):
        directory = self.corpus / "restricted"
        directory.mkdir()
        (directory / "notes.md").write_text("Archived notes from the observatory.", encoding="utf-8")
        (self.corpus / ".hidden").mkdir()
        (self.corpus / ".hidden" / "notes.md").write_text("Hidden chapter.", encoding="utf-8")
        (self.corpus / "link").symlink_to(directory, target_is_directory=True)
        generation = build(self.db, chunks_from(self.corpus))
        self.assertEqual(Search(self.db).count, 2)
        scandir = os.scandir

        def denied(path):
            if Path(path) == directory:
                raise PermissionError("injected directory read failure")
            return scandir(path)

        with patch("os.scandir", side_effect=denied), self.assertRaises(PermissionError):
            build(self.db, chunks_from(self.corpus))
        self.assertEqual((self.db / "CURRENT").read_text().strip(), generation)
        self.assertEqual(Search(self.db).search("archived", "bm25", 1)[0].source, "restricted/notes.md")

    def test_partial_write_is_not_selected(self):
        generation = build(self.db, chunks_from(self.corpus))

        def interrupted():
            for i in range(257):
                yield Chunk(str(i), "incomplete.txt", None, i, "Incomplete corpus")
            raise OSError("simulated interruption after writing a batch")

        with self.assertRaisesRegex(OSError, "simulated interruption"):
            build(self.db, interrupted())
        self.assertEqual((self.db / "CURRENT").read_text().strip(), generation)
        self.assertEqual(Search(self.db).search("incomplete", "bm25", 3), [])

    def test_fixed_vector_benchmark_never_confuses_rank_with_recall(self):
        self.assertEqual(ranked_metrics(["x", "a", "a"], {"a", "b"}), (0.5, 0.5))
        reports = [measure(mode, "fixed", "recursive", 3, 1) for mode in MODES]
        self.assertEqual([report["recall"] for report in reports], [0.75, 1.0, 1.0])
        self.assertTrue(all(report["queries"][-1]["no_answer"] for report in reports))
        self.assertEqual(reports[0]["queries"][0]["ranked"], [])
        self.assertEqual(reports[1]["queries"][2]["ranked"][0], "template")
        self.assertEqual(reports[2]["queries"][2]["ranked"][0], "manual")

    def test_ask_and_static_assets(self):
        write_pdf(self.corpus / "record.pdf")
        build(self.db, chunks_from(self.corpus))
        api = TestClient(create_app(Search(self.db)), base_url="http://127.0.0.1")
        for path in ("/", "/assets/search.js", "/assets/style.css"):
            self.assertEqual(api.get(path).status_code, 200)
        self.assertEqual(api.get("/", headers={"Host": "untrusted.invalid"}).status_code, 400)
        for mode in MODES:
            response = api.post("/ask", json={"question": " southern ", "mode": mode, "k": 1})
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["answer_mode"], "extractive_mock")
            self.assertEqual(data["answer"], "[1] Southern antenna")
            self.assertEqual(data["sources"][0]["source"], "record.pdf")
            self.assertEqual(data["sources"][0]["page"], 3)
        empty = api.post("/ask", json={"question": "unfindable", "mode": "bm25"}).json()
        self.assertEqual(empty["sources"], [])
        self.assertIn("見つかりません", empty["answer"])
        for invalid in ({"question": " "}, {"question": "x", "k": True},
                        {"question": "x", "k": 21}, {"question": "x", "mode": "invalid"}):
            self.assertEqual(api.post("/ask", json=invalid).status_code, 422)


if __name__ == "__main__":
    unittest.main()
