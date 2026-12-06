from collections import Counter
from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch

from mini_sql import SQLError
from tests.reference import load, select
from tests.test_join import LEFT, RIGHT, SCHEMA_L, JOIN_SQL, join_database


class IndexPlanSQL(unittest.TestCase):
    def setUp(self):
        self.db = join_database()
        self.db.create_index("LHS", "k")
        self.db.create_index("lhs", "label")

    def test_hash_index_preserves_duplicate_hits_and_residuals(self):
        cases = {
            "k = 1": [("A",), ("A",)],
            "3 = k": [],
            "1 = k AND (label <> 'Z' OR k IS NULL)": [("A",), ("A",)],
            "label = 'A' AND (1 = k AND label <> 'A')": [],
            "'N' = label AND k IS NULL": [("N",)],
        }
        with closing(sqlite3.connect(":memory:")) as ref:
            load(ref, "lhs", SCHEMA_L, LEFT)
            for predicate, expected in cases.items():
                sql = f"select t.label from lhs as t where {predicate}"
                with self.subTest(sql=sql):
                    self.assertEqual(Counter(select(ref, sql)), Counter(expected))
                    self.assertEqual(Counter(self.db.run(sql)), Counter(expected))
                    self.assertEqual(Counter(self.db.run(sql, access="scan")), Counter(expected))
                    self.assertIn("IndexLookup", self.db.run("EXPLAIN " + sql))
                    self.assertIn("TableScan", self.db.run("EXPLAIN " + sql, access="scan"))

    def test_scan_fallback_and_conjunction_eligibility(self):
        for predicate in ["k = 1 OR k IS NULL", "(k = 1 OR k = 2) AND k >= 0",
                          "k = NULL", "k >= 1", "k = k", "NULL IS NULL"]:
            sql = "select label from lhs where " + predicate
            with self.subTest(sql=sql):
                self.assertIn("TableScan", self.db.run("EXPLAIN " + sql))
                self.assertEqual(self.db.run(sql), self.db.run(sql, access="scan"))
        self.assertEqual(self.db.run("select label from lhs where k = 1 OR k IS NULL"),
                         [("A",), ("A",), ("N",)])
        query = "EXPLAIN select label from lhs where (label = 'A' OR k IS NULL) AND (k > 0 AND 1 = k)"
        self.assertIn("IndexLookup lhs.k", self.db.run(query))

    def test_first_eligible_and_explain_does_not_execute(self):
        with patch("mini_sql.engine.run", side_effect=AssertionError("executed query")):
            plan = self.db.run("EXPLAIN select label from lhs where label = 'A' AND k = 1")
            self.assertEqual(plan.splitlines(), [
                "Project lhs.label", "  Filter WHERE", "    IndexLookup lhs.label AS lhs (lhs.label = 'A')",
            ])
        self.assertIn("IndexLookup lhs.k",
                      self.db.run("EXPLAIN select label from lhs where k = 1 AND label = 'A'"))

    def test_catalog_errors_and_join_threshold(self):
        for table, column in [("lhs", "k"), ("lhs", "missing"), ("missing", "k"), ("lhs", "*")]:
            with self.subTest(table=table, column=column), self.assertRaises(SQLError):
                self.db.create_index(table, column)
        with self.assertRaises(SQLError):
            self.db.prepare("select * from lhs", access="unknown")
        with self.assertRaises(SQLError):
            self.db.prepare(JOIN_SQL, join="unknown")

        for sizes, expected in [((8, 8), "NestedLoopJoin"), ((5, 13), "HashJoin")]:
            db = join_database((LEFT * 3)[:sizes[0]], (RIGHT * 4)[:sizes[1]])
            db.create_index("lhs", "k")
            plan = db.run("EXPLAIN " + JOIN_SQL + " WHERE l.k = 1")
            self.assertIn(expected, plan)
            self.assertNotIn("IndexLookup", plan)
            self.assertIn("HashJoin", db.run("EXPLAIN " + JOIN_SQL, join="hash"))
            self.assertIn("NestedLoopJoin", db.run("EXPLAIN " + JOIN_SQL, join="nested"))
