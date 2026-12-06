"""Reference solutions for the SQL executor kata."""

from collections import defaultdict


def make_index(rows, column):
    buckets = defaultdict(list)
    for row in rows:
        key = row[column]
        if key is not None:
            buckets[key].append(row)
    return dict(buckets)


def index_lookup(index, key):
    return list(index.get(key, ())) if key is not None else []


def hash_join(left, right, left_key, right_key):
    index = make_index(right, right_key)
    return [lhs + rhs for lhs in left if lhs[left_key] is not None
            for rhs in index.get(lhs[left_key], ())]


def choose_access(predicate, indexed):
    pending = [predicate]
    while pending:
        node = pending.pop()
        if node is None:
            continue
        op, *parts = node
        if op == "AND":
            pending.extend(reversed(parts))
        elif op == "=":
            column, literal = parts
            if column in indexed and literal is not None:
                return ("IndexLookup", column, literal)
    return ("TableScan",)
