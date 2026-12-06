"""Exercises for join multiplicity, hash index access and plan selection."""


def make_index(rows, column):
    """Map each non-NULL key to the list of rows for that key."""
    raise NotImplementedError("TODO: build buckets without losing duplicate rows")


def index_lookup(index, key):
    """Return matching rows, including duplicates, or an empty list."""
    raise NotImplementedError("TODO: handle missing keys and NULL")


def hash_join(left, right, left_key, right_key):
    """Return a list of concatenated rows for all non-NULL key matches."""
    raise NotImplementedError("TODO: build right-side buckets and probe with each left row")


def choose_access(predicate, indexed):
    """Return ('TableScan',) or ('IndexLookup', column, literal)."""
    raise NotImplementedError("TODO: search conjunctions for a non-NULL indexed equality")
