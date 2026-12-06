from collections import Counter
from contextlib import closing
from itertools import groupby, product
import random
import sqlite3
import unittest

from mini_sql import Database, SQLError, parse
from mini_sql.engine import bind, evaluate
from tests.reference import load, select


A_SCHEMA = [("id", int), ("k", int), ("label", str)]
B_SCHEMA = [("other_id", int), ("k", int), ("note", str)]
NAMES = [None, "", "Ada", "ada", "O'Reilly", "猫", "😀"]


def fixtures(seed):
    rng = random.Random(seed)

    def rows():
        return [(i, rng.choice([None, -2, 0, 0, 1, 2, 3]), rng.choice(NAMES))
                for i in range(rng.randrange(25))]

    return rows(), rows()


def literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, int):
        return str(value)
    return "'" + value.replace("'", "''") + "'"


def queries(seed):
    rng = random.Random(seed + 1_000)
    key = rng.choice([-2, 0, 1, 2, 3, 9])
    label = literal(rng.choice(NAMES[1:]))
    predicates = [
        f"k = {key}", f"{label} = label", f"k = {key} and label != {label}",
        f"label = {label} or k IS NULL and id >= 2",
        f"(k IS NULL or k <> {key}) AND (label < {label} OR label IS NULL)",
        f"label <= {label} AND k IS NOT NULL", "k = NULL or label is null",
        f"k >= {key} AND k <= {key + 2}", "(k = 1 AND label IS NULL) OR id > 10",
    ]
    for predicate in predicates:
        yield f"SELECT k, label, label FROM a WHERE {predicate}", False, ("auto", "scan"), ("auto",)
        yield (f"SELECT label FROM a WHERE {predicate} ORDER BY k DESC, label ASC, id DESC",
               True, ("auto", "scan"), ("auto",))

    join = " FROM a AS x INNER JOIN b AS y ON y.k = x.k"
    for index, (suffix, ordered) in enumerate([
        ("", False),
        (f" WHERE x.label = {label} OR y.note <> {label}", False),
        (" WHERE x.label = y.note OR y.note IS NULL", False),
        (f" WHERE y.k > {key} ORDER BY x.label DESC, y.note ASC, x.id, y.other_id DESC", True),
    ]):
        projection = "*" if index == 2 else "x.label, y.note"
        yield f"SELECT {projection}" + join + suffix, ordered, ("auto",), ("nested", "hash", "auto")


class SQLiteDifferential(unittest.TestCase):
    def test_generated_sql_in_all_physical_paths(self):
        for seed in range(40):
            left, right = fixtures(seed)
            db = Database()
            db.add_table("a", A_SCHEMA, left)
            db.add_table("b", B_SCHEMA, right)
            for key in ("k", "label"):
                db.create_index("a", key)
            with closing(sqlite3.connect(":memory:")) as ref:
                load(ref, "a", A_SCHEMA, left)
                load(ref, "b", B_SCHEMA, right)
                for sql, ordered, access_modes, joins in queries(seed):
                    expected = select(ref, sql)
                    compare = list if ordered else Counter
                    for access in access_modes:
                        for join in joins:
                            with self.subTest(seed=seed, sql=sql, access=access, join=join):
                                rows = db.run(sql, join=join, access=access)
                                self.assertEqual(compare(rows), compare(expected))

    def test_ordered_ties_preserve_the_bag_within_each_key(self):
        values = [(0, None, "n"), (1, None, "x"), (2, 1, "a"), (3, 1, "b"),
                  (4, 1, "a"), (5, 2, "c")]
        db = Database()
        db.add_table("a", A_SCHEMA, values)
        sql = "select k, label from a order by k desc"

        def groups(rows):
            return [(key, Counter(group)) for key, group in groupby(rows, key=lambda row: row[0])]

        with closing(sqlite3.connect(":memory:")) as ref:
            load(ref, "a", A_SCHEMA, values)
            self.assertEqual(groups(db.run(sql)), groups(select(ref, sql)))


    def test_three_valued_intermediates_and_numeric_token_boundary(self):
        with closing(sqlite3.connect(":memory:")) as ref:
            for lhs, rhs, op in product(("1=1", "1=0", "1=NULL"),
                                        ("1=1", "1=0", "1=NULL"), ("AND", "OR")):
                condition = f"({lhs}) {op} ({rhs})"
                with self.subTest(condition=condition):
                    predicate = parse(f"SELECT k FROM a WHERE {condition}").where
                    expected = ref.execute(f"SELECT {condition}").fetchone()[0]
                    state = evaluate(bind(predicate, ()), ())
                    self.assertIs(state, None if expected is None else bool(expected))
            with self.assertRaises(sqlite3.OperationalError):
                ref.execute("SELECT 1 WHERE 1=01OR 1=2")
            with self.assertRaises(SQLError):
                parse("SELECT k FROM a WHERE k=01OR k=2")
