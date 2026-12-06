import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from reference import FullScan
from search_engine import Index


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CORPUS = FIXTURES / "corpus.jsonl"
DOCUMENTS = [(row["id"], row["text"]) for row in map(json.loads, CORPUS.read_text().splitlines())]
QUERIES = json.loads((FIXTURES / "queries.json").read_text())


class SearchTests(unittest.TestCase):
    def assert_rankings_close(self, actual, expected):
        self.assertEqual([row[0] for row in actual], [row[0] for row in expected])
        for (_, score), (_, reference_score) in zip(actual, expected):
            self.assertGreater(score, 0)
            self.assertTrue(math.isclose(score, reference_score, rel_tol=1e-12, abs_tol=1e-12))

    def test_fixed_rankings_and_top_k(self):
        index = Index(DOCUMENTS)
        reference = FullScan(DOCUMENTS)
        for fixture in QUERIES:
            for k in (1, 2, 3, 10):
                query = fixture["query"]
                with self.subTest(query=query, k=k):
                    ranking = index.search(query, k)
                    self.assertEqual([row[0] for row in ranking], fixture["ranking"][:k])
                    self.assertTrue(set(row[0] for row in ranking) <= set(fixture["relevant"]))
                    self.assert_rankings_close(ranking, reference.search(query, k))

    def test_hand_calculated_scores(self):
        match = Index(DOCUMENTS).search("alpha")
        self.assert_rankings_close(match, [("a", math.log(2.8) * 55 / 49), ("b", math.log(2.8) * 110 / 119)])

    def test_document_membership_keeps_all_matching_postings(self):
        self.assertEqual([row[0] for row in Index(DOCUMENTS).search("beta")], ["c", "d", "a"])

    def test_tied_cutoff_uses_document_id_not_insertion_order(self):
        index = Index(reversed(DOCUMENTS))
        self.assertEqual(index.search("delta", 1)[0][0], "c")

    def test_equal_term_contributions_tie_when_added_in_a_different_order(self):
        documents = [("b", "x x y y y y y y z"), ("a", "x y y z z z z z z")]
        index = Index(documents)
        results = index.search("x y z", 2)
        self.assertEqual(results[0][1], results[1][1])
        self.assert_rankings_close(index.search("x y z", 1), FullScan(documents).search("x y z", 1))
        self.assertEqual(results[0][0], "a")

    def test_reference_on_varied_document_lengths(self):
        generator = random.Random(71)
        vocabulary = ["alpha", "beta", "gamma", "delta", "sigma", "Straße"]
        documents = [(str(number), " ".join(generator.choices(vocabulary, k=number % 11)))
                     for number in range(45)]
        index, reference = Index(documents), FullScan(documents)
        for query in ("alpha", "alpha ALPHA beta", "STRASSE sigma", "gamma beta delta", "unknown"):
            for k in (1, 7, 50):
                with self.subTest(query=query, k=k):
                    self.assert_rankings_close(index.search(query, k), reference.search(query, k))

    def test_empty_corpus_and_empty_documents(self):
        self.assertEqual(Index([]).search("anything"), [])
        self.assertEqual(Index([("a", "  \t")]).search("anything"), [])

    def test_casefold_and_punctuation(self):
        index = Index([("a", "Straße\talpha,"), ("b", "alpha")])
        self.assertEqual([row[0] for row in index.search("STRASSE ALPHA,")], ["a"])
        self.assertEqual([row[0] for row in index.search("alpha")], ["b"])

    def test_rejects_invalid_input(self):
        for k in (0, -1, 1.5, True):
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "positive integer"):
                Index([]).search("", k)
        for documents in ([('', "text")], [("a", None)], [(1, "text")]):
            with self.subTest(documents=documents), self.assertRaisesRegex(ValueError, "string"):
                Index(documents)
        with self.assertRaisesRegex(ValueError, "duplicate document id"):
            Index([("a", ""), ("a", "text")])


class CommandLineTests(unittest.TestCase):
    def run_cli(self, path, query, *options):
        return subprocess.run([sys.executable, "-m", "search_engine", str(path), query, *options],
                              text=True, capture_output=True, timeout=5)

    def test_json_output(self):
        process = self.run_cli(CORPUS, "delta", "--top-k", "1")
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, "")
        self.assertEqual(json.loads(process.stdout)[0]["id"], "c")
        self.assertEqual(json.loads(self.run_cli(CORPUS, "unknown").stdout), [])

    def test_invalid_corpus_fails_without_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.jsonl"
            for data, diagnostic in ((b'{"id":"a","text":""}\n{', "line 2"),
                                     (b'{"id":"a"}', "id and text"),
                                     (b'{"id":"a","id":"b","text":""}', "duplicate object key"),
                                     (b'{"id":"a","text":""}\n{"id":"a","text":"x"}', "duplicate"),
                                     (b'\xff', "decode")):
                with self.subTest(diagnostic=diagnostic):
                    path.write_bytes(data)
                    process = self.run_cli(path, "a")
                    self.assertEqual(process.returncode, 2, process.stderr)
                    self.assertEqual(process.stdout, "")
                    self.assertIn(diagnostic, process.stderr)
            path.write_text("\n\t\n", encoding="utf-8")
            self.assertEqual(json.loads(self.run_cli(path, "a").stdout), [])
        process = self.run_cli(CORPUS, "", "--top-k", "0")
        self.assertEqual(process.returncode, 2, process.stderr)
        self.assertIn("positive integer", process.stderr)
