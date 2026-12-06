"""Fixed schedules shared by tests and the performance harness."""

from raft import Cluster
from tests.contract import NODES, SEED


def of_kind(cluster, kind):
    return [event for event in cluster.trace if event["kind"] == kind]


def leader(cluster, choices=NODES):
    current = [node for node in choices if cluster.snapshot(node)["role"] == "leader"]
    if len(current) != 1:
        raise AssertionError(f"expected one leader among {choices} at tick {cluster.now}: {current}")
    return current[0]


def normal(seed=SEED):
    cluster = Cluster(seed)
    cluster.run(35)
    cluster.submit("A", "base", "put", "base", "v1")
    cluster.run(60)
    cluster.submit("A", "temp", "put", "temp", "v2")
    cluster.run(85)
    cluster.submit("A", "remove", "delete", "temp")
    cluster.run(110)
    return cluster


def partitioned(seed=SEED):
    cluster = Cluster(seed)
    cluster.run(35)
    cluster.submit("A", "base", "put", "base", "v1")
    cluster.run(50)
    cluster.isolate("A")
    cluster.submit("A", "lost", "put", "lost", "orphan")
    cluster.run(120)
    next_leader = leader(cluster, ("B", "C"))
    cluster.submit(next_leader, "new", "put", "new", "v2")
    cluster.run(140)
    cluster.submit(next_leader, "delete", "delete", "base")
    cluster.run(160)
    cluster.heal()
    cluster.run(220)
    return cluster


def older_prefix():
    cluster = Cluster(SEED)
    cluster.run(35)
    # Replicate the request to B, but keep A from seeing any positive reply.
    cluster.link("B", "A", up=False)
    cluster.link("C", "A", up=False)
    cluster.link("A", "C", up=False)
    cluster.submit("A", "hold", "put", "hold", "v1")
    cluster.run(45)
    cluster.stop("A")
    cluster.heal()
    cluster.run(120)
    return cluster


def restart_case(point, action):
    cluster = Cluster(SEED)
    cluster.run(35)
    cluster.submit("A", "base", "put", "base", "v1")
    cluster.run(55)
    cluster.crash_at("A", point, action)
    cluster.submit("A", "interrupted", "put", "inflight", "v2")
    cluster.run(70)
    stopped_view = cluster.snapshot("A")
    cluster.run(130)
    current = leader(cluster, ("B", "C"))
    cluster.submit(current, "successor", "put", "next", "v3")
    cluster.run(148)
    cluster.restart("A")
    restarted_view = cluster.snapshot("A")
    cluster.run(225)
    return cluster, stopped_view, restarted_view


def generated(seed):
    import random
    from raft import Append, Appended, Vote, Voted
    from tests.contract import GENERATED_POINTS

    rng = random.Random(seed ^ 0x20261206)
    cluster = Cluster(seed)
    for i in range(GENERATED_POINTS):
        cluster.run(35 + 9 * i)
        node, peer = rng.sample(NODES, 2)
        choice = rng.randrange(10)
        key = f"k{rng.randrange(5)}"
        if choice <= 3:
            cluster.submit(node, f"op-{i}", "put", key, f"v{i}")
        elif choice == 4:
            cluster.submit(node, f"op-{i}", "delete", key)
        elif choice == 5:
            cluster.link(node, peer, up=bool(rng.randrange(2)))
        elif choice == 6:
            cluster.drop_next(node, peer, rng.choice((Vote, Voted, Append, Appended)))
        elif choice == 7:
            cluster.stop(node)
        elif choice == 8:
            cluster.restart(node)
        else:
            cluster.set_delay(node, peer, rng.randint(1, 30))

    # The bounded eventual-delivery phase is separate from the safety checks.
    cluster.heal()
    for node in NODES:
        cluster.restart(node)
    cluster.run(570)
    cluster.submit(leader(cluster), "settled", "put", "settled", "yes")
    cluster.run(660)
    return cluster
