"""Run a query against the built-in sample tables."""

import argparse
from pprint import pprint

from . import Database, SQLError, parse


DEMO = """SELECT p.name, o.item FROM people AS p
INNER JOIN orders AS o ON p.id = o.person_id
WHERE o.item <> 'pen'
ORDER BY p.name, o.item"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sql", nargs="?", default=DEMO, help="one query, quoted as a shell argument")
    cli.add_argument("--trace", action="store_true", help="show AST and physical plan")
    args = cli.parse_args()

    database = Database()
    database.add_table("people", [("id", int), ("name", str)],
                       [(1, "Ada"), (2, "Lin"), (3, "Sam"), (None, "Unknown")])
    database.add_table("orders", [("person_id", int), ("item", str)],
                       [(1, "book"), (1, "pen"), (1, "book"), (2, "lamp"),
                        (3, None), (5, "unmatched"), (None, "orphan")])
    database.create_index("people", "name")
    try:
        query = parse(args.sql)
        plan = database.plan(query)
    except SQLError as error:
        cli.error(str(error))
    if args.trace:
        print("AST")
        pprint(query, sort_dicts=False)
        print("Plan")
    if args.trace or query.explain:
        print(plan.explain())
    if not query.explain:
        if args.trace:
            print("Rows")
        pprint(plan.execute())


if __name__ == "__main__":
    main()
