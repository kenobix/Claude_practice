"""SQLite oracle, independent of the executor and its AST."""

import sqlite3


def load(connection, name, schema, rows):
    names_and_types = ", ".join(
        f'"{column}" {"INTEGER" if kind is int else "TEXT"}' for column, kind in schema
    )
    connection.execute(f'CREATE TABLE "{name}" ({names_and_types})')
    placeholders = ", ".join("?" for _ in schema)
    connection.executemany(f'INSERT INTO "{name}" VALUES ({placeholders})', rows)


def select(connection, sql):
    return connection.execute(sql).fetchall()
