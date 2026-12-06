from collections import Counter
from contextlib import closing
import sqlite3
import unittest

from mini_sql import Database, SQLError
from tests.reference import load, select


SCHEMA_L = [("k", int), ("label", str)]
SCHEMA_R = [("k", int), ("entry", str)]
LEFT = [(1, "A"), (1, "A"), (2, "B"), (None, "N")]
RIGHT = [(1, "x"), (1, "y"), (3, "z"), (None, "n")]
JOIN_SQL = "select l.label, r.entry from lhs as l inner join rhs as r on r.k = l.k"


def join_database(left=LEFT, right=RIGHT):
    db = Database()
    db.add_table("lhs", SCHEMA_L, left)
    db.add_table("rhs", SCHEMA_R, right)
    return db


class JoinSQL(unittest.TestCase):
    def compare(self, left, right, sql=JOIN_SQL):
        db = join_database(left, right)
        with closing(sqlite3.connect(":memory:")) as ref:
            load(ref, "lhs", SCHEMA_L, left)
            load(ref, "rhs", SCHEMA_R, right)
            expected = Counter(select(ref, sql))
        for strategy in ("nested", "hash", "auto"):
            with self.subTest(strategy=strategy, size=(len(left), len(right))):
                self.assertEqual(Counter(db.run(sql, join=strategy)), expected)
        return expected

    def test_duplicate_matches_and_nulls(self):
        expected = self.compare(LEFT, RIGHT)
        self.assertEqual(expected, Counter({("A", "x"): 2, ("A", "y"): 2}))

    def test_empty_unmatched_and_skewed_inputs(self):
        for left, right in [([], RIGHT), (LEFT, []), ([], []), ([(5, "A")], RIGHT)]:
            self.assertEqual(self.compare(left, right), Counter())
        expected = self.compare([(1, "duplicate")] * 23 + [(None, "N")],
                                [(1, "same")] * 19 + [(2, "other"), (None, "n")])
        self.assertEqual(expected, Counter({("duplicate", "same"): 23 * 19}))

    def test_self_join_and_right_column_offset(self):
        db = join_database()
        sql = "select l.k, r.label from lhs as l inner join lhs as r on l.label = r.label where l.k = 1"
        for strategy in ("hash", "nested"):
            self.assertEqual(db.run(sql, join=strategy), [(1, "A")] * 4)
        db.add_table("wide", [("spare", str), ("key", int), ("extra", str)], [
            ("ignore", 2, "found"), ("ignore", None, "no"),
        ])
        sql = "select wide.extra from lhs inner join wide on lhs.k = wide.key"
        self.assertEqual(db.run(sql, join="hash"), [("found",)])

    def test_reject_ambiguous_unknown_and_incompatible_columns(self):
        db = join_database()
        for sql in [
            "select k from lhs inner join rhs on lhs.k=rhs.k",
            "select lhs.k from lhs inner join rhs on k=rhs.k",
            "select lhs.k from lhs inner join rhs on lhs.k=lhs.k",
            "select lhs.k from lhs inner join rhs on lhs.k=rhs.entry",
            "select lhs.k from lhs inner join rhs on lhs.k=rhs.missing",
            "select lhs.k from lhs inner join rhs on lhs.k<>rhs.k",
            "select x.k from lhs as x inner join rhs as x on x.k=x.k",
            "select lhs.k from lhs inner join rhs on lhs.k=rhs.k order by k",
            "select lhs.k from lhs left join rhs on lhs.k=rhs.k",
        ]:
            with self.subTest(sql=sql), self.assertRaises(SQLError):
                db.run(sql)
