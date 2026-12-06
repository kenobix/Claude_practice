"""Acceptance constants and outcomes fixed before the Raft implementation."""

SEED = 391206
GENERATED_SEEDS = range(SEED, SEED + 32)
GENERATED_POINTS = 40
NODES = ("A", "B", "C")
NORMAL_REPLIES = ("base", "temp", "remove")
NORMAL_KV = {"base": "v1"}
PARTITION_REPLIES = ("base", "new", "delete")
PARTITION_KV = {"new": "v2"}
OLD_PREFIX_KV = {"hold": "v1", "next": "v2"}
