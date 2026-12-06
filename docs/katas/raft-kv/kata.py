"""Core decisions for voting, commitment and suffix repair in Raft."""


def may_vote(voted_for, candidate, local_tail, candidate_tail):
    """Decide a vote using (last term, last index) tuples in the request's term."""
    raise NotImplementedError("TODO: check the vote record and log freshness")


def commit_position(term, terms, matched, previous):
    """Choose a new directly committed position, or keep previous."""
    raise NotImplementedError("TODO: count replicas and require the current term")


def repair(log, prev_index, prev_term, incoming):
    """Return the repaired log, or None if the preceding entry fails to match."""
    raise NotImplementedError("TODO: check the anchor and replace only the conflicting suffix")
