"""Small reference solutions for the three Raft decisions."""


def may_vote(voted_for, candidate, local_tail, candidate_tail):
    return voted_for in (None, candidate) and candidate_tail >= local_tail


def commit_position(term, terms, matched, previous):
    for index in range(len(terms), previous, -1):
        if terms[index - 1] == term and sum(position >= index for position in matched) >= 2:
            return index
    return previous


def repair(log, prev_index, prev_term, incoming):
    if prev_index > len(log):
        return None
    known = log[prev_index - 1][0] if prev_index else 0
    if known != prev_term:
        return None
    for offset, entry in enumerate(incoming, prev_index):
        if offset == len(log) or log[offset][0] != entry[0]:
            return (*log[:offset], *incoming[offset - prev_index:])
    return tuple(log)
