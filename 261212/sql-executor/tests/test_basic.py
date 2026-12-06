import unittest

from mini_sql import Database, SQLError, parse
from mini_sql.syntax import Boolean, Column, Comparison, Literal, NullCheck, tokenize


class BasicSQL(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.db.add_table("ITEMS", [("k", int), ("name", str), ("seq", int)], [
            (None, "none", 1), (-1, "O'Reilly", 2), (2, "猫", 3),
            (2, "猫", 4), (2, "Ada", 5),
        ])

    def test_ast_precedence_and_quotes(self):
        sql = "ExPLAIN SELECT t.K FROM ITEMS AS T WHERE k=+2 OR name='O''Reilly' AND k<>-2;"
        query = parse(sql)
        self.assertTrue(query.explain)
        self.assertEqual(query.columns, (Column("t", "k"),))
        self.assertEqual(query.where, Boolean("or", (
            Comparison(Column(None, "k"), "=", Literal(2)),
            Boolean("and", (Comparison(Column(None, "name"), "=", Literal("O'Reilly")),
                            Comparison(Column(None, "k"), "<>", Literal(-2)))),
        )))
        self.assertEqual(tokenize("SELECT k")[1].position, 7)
        self.assertEqual(parse("select k from items where (k is not null)").where,
                         NullCheck(Column(None, "k"), True))

    def test_selection_three_valued_and_parentheses(self):
        values = self.db.run("select seq from items where k = NULL OR k = 2 AND seq < 5 order by seq")
        self.assertEqual(values, [(3,), (4,)])
        values = self.db.run("select seq from items where k IS NULL OR k = 2 AND seq > 3 order by seq")
        self.assertEqual(values, [(1,), (4,), (5,)])
        self.assertEqual(self.db.run("select seq from items where (k IS NULL OR k = 2) AND seq < 4 order by seq"),
                         [(1,), (3,)])
        self.assertEqual(self.db.run("select seq from items where NULL <> NULL OR NULL IS NOT NULL"), [])

    def test_order_and_duplicate_projection(self):
        sql = "select name, name from items order by k desc, name asc, seq desc"
        self.assertEqual(self.db.run(sql), [
            ("Ada", "Ada"), ("猫", "猫"), ("猫", "猫"), ("O'Reilly", "O'Reilly"), ("none", "none"),
        ])
        self.assertEqual(self.db.run("select * from items order by k asc, seq desc")[0],
                         (None, "none", 1))
        self.assertEqual(self.db.run("select seq from items where name = 'O''Reilly'"), [(2,)])

    def test_bad_sql_is_rejected_before_execution(self):
        statements = [
            "select missing from items", "select k from missing",
            "select items.k from items as t", "select k from items order by missing",
            "select k from items where k = '2'", "select k from items where k = 1.5",
            "select k from items where k = 9223372036854775808",
            "select k from items where k = -9223372036854775809",
            "select k from items where k = 'broken", "select k from items where k = 'nul\x00'",
            "select k from items where k = 'bad\ud800'",
            "select k from items; select k from items", "SELECT k FROM items -- comment",
            "select 1 from items", "select items.* from items", "select k from items order by 1",
            "select k from items where k = 1 = 2", "select distinct k from items",
            "select k from items where k=01OR k=2", "select k from items where k = --1",
            "select k from items where k is 2", "select k from items order by k nulls last",
            'select "k" from items', "delete from items", "select k from items where k = ?", "",
        ]
        for sql in statements:
            with self.subTest(sql=sql), self.assertRaises(SQLError):
                self.db.run(sql)

    def test_integer_and_resource_boundaries(self):
        valid = "select k from items where " + "(" * 32 + "k = - 0001" + ")" * 32
        self.assertEqual(self.db.run(valid), [(-1,)])
        for sql in (
            "select k from items where " + "(" * 33 + "k=1" + ")" * 33,
            "select k from items where " + " OR ".join(["k=1"] * 260),
            " " * 16_385,
        ):
            with self.subTest(length=len(sql)), self.assertRaises(SQLError):
                parse(sql)
        self.assertEqual(self.db.run("select k from items where k >= -9223372036854775808 and k <= 9223372036854775807"),
                         [(-1,), (2,), (2,), (2,)])

    def test_catalog_is_typed_and_snapshotted(self):
        database = Database()
        rows = [[1], [None]]
        database.add_table("copy", [("k", int)], rows)
        rows[0][0] = 7
        self.assertEqual(database.run("select k from copy order by k asc"), [(None,), (1,)])
        for schema, rows in [
            ([], []), ([("k", int), ("K", str)], []), ([("k", bool)], []),
            ([("k", int)], [(True,)]), ([("k", int)], [(1.0,)]),
            ([("k", int)], [(2**63,)]), ([("k", int)], [(1, 2)]),
            ([("k", str)], [(b"x",)]), ([("k", str)], [("a\0b",)]),
            ([("k", str)], [("\ud800",)]), ([("k", str)], ""),
        ]:
            with self.subTest(schema=schema, rows=rows), self.assertRaises(SQLError):
                database.add_table("invalid", schema, rows)
        database.add_table("invalid", [("k", int)], [])
        self.assertEqual(database.run("select * from invalid"), [])
        with self.assertRaises(SQLError):
            database.add_table("COPY", [("k", int)], [])

    def test_explain_names_operators_without_running(self):
        plan = self.db.run("EXPLAIN select k from items where k is not null order by seq desc;")
        self.assertEqual(plan.splitlines(), ["Project items.k", "  Sort items.seq DESC",
                                             "    Filter WHERE", "      TableScan items AS items (5 rows)"])

    def test_catalog_lookup_uses_the_same_identifier_rules_as_registration(self):
        self.assertIs(self.db.table("ItEmS"), self.db.table("items"))
        for name in ([], "SELECT", "not a table name"):
            with self.subTest(name=name), self.assertRaisesRegex(SQLError, "invalid identifier"):
                self.db.table(name)
        with self.assertRaisesRegex(SQLError, "unknown table"):
            self.db.table("missing")
