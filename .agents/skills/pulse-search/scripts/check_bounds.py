"""Tiny Pulse regression. Run directly with Python 3, no extra packages."""
from itertools import permutations, product

# Edge weights are (cost, time). Positive times permit immediate budget cuts.
EDGES = {
    "SA": (1, 4), "SB": (3, 1), "ST": (15, 1), "AC": (1, 2),
    "AT": (10, 1), "BC": (1, 1), "BT": (9, 1), "CT": (2, 3),
}
NODES = "SABCT"


def require(condition, details):
    if not condition:
        raise AssertionError(details)


def weight(path, edges):
    arcs = [edges[a + b] for a, b in zip(path, path[1:])]
    return sum(c for c, _ in arcs), sum(t for _, t in arcs)


def paths(start, allowed, edges):
    """Enumerate every legal elementary prefix, including the empty extension."""
    for size in range(len(allowed) + 1):
        for tail in permutations(allowed, size):
            path = start + "".join(tail)
            if "T" not in path[:-1] and all(a+b in edges for a, b in zip(path, path[1:])):
                yield path


def truth(edges, budget):
    """Map each reachable prefix to its exact constrained suffix cost."""
    result = {}
    for prefix in paths("S", NODES[1:], edges):
        left = budget - weight(prefix, edges)[1]
        if left < 0:
            continue
        unused = [v for v in NODES if v not in prefix]
        suffixes = paths(prefix[-1], unused, edges)
        result[prefix] = min(
            (weight(p, edges)[0] for p in suffixes
             if p.endswith("T") and weight(p, edges)[1] <= left),
            default=float("inf"),
        )
    return result


def relaxed(edges):
    dist = dict.fromkeys(NODES, float("inf"))
    dist["T"] = 0
    for _ in range(len(NODES) - 1):
        for (u, v), (cost, _) in edges.items():
            dist[u] = min(dist[u], cost + dist[v])
    return dist


def audit(bounds, exact):
    for prefix, remaining in exact.items():
        lb = bounds[prefix[-1]]
        require(lb <= remaining, (prefix, lb, remaining))


def solve(edges, order, budget, bounds, seed=None):
    best = float("inf")
    if seed:
        legal = (seed[0] == "S" and seed[-1] == "T" and
                 len(set(seed)) == len(seed) and
                 all(a+b in edges for a, b in zip(seed, seed[1:])))
        if legal:
            cost, time = weight(seed, edges)
            if time <= budget:
                best = cost

    def visit(path, g, left):
        nonlocal best
        v = path[-1]
        if left < 0 or g + bounds[v] >= best:
            return
        if v == "T":
            best = g
            return
        for w in order[v]:
            if w not in path:
                c, t = edges[v+w]
                visit(path+w, g+c, left-t)

    visit("S", 0, budget)
    return best


def check_cycle():
    # Without elementarity, S-A-C-A-T costs 4 instead of the legal 6.
    edges = {"SA": (2, 1), "AC": (1, 1), "CA": (-3, 1), "AT": (4, 1)}
    order = {v: [w for u, w in edges if u == v] for v in NODES}
    exact = truth(edges, 4)
    bounds = relaxed(edges)
    audit(bounds, exact)
    require(exact["S"] == 6, exact)
    require(solve(edges, order, 4, bounds) == 6, "Repeated vertex accepted")


def main():
    check_cycle()
    bounds = relaxed(EDGES)
    wrong = dict(bounds, S=5)
    orders = list(product(*(permutations([w for u, w in EDGES if u == v])
                            for v in NODES)))
    checks = labels = 0
    for budget in range(21):
        exact = truth(EDGES, budget)
        audit(bounds, exact)
        labels += len(exact)
        for choices in orders:
            order = dict(zip(NODES, choices))
            for table in (bounds, wrong):
                require(solve(EDGES, order, budget, table) == exact["S"], (budget, order))
            # The cost-4 witness at budget 9 becomes stale at tighter budgets.
            for seed in ("SACT", "ST", "SAT", "SXT"):
                got = solve(EDGES, order, budget, bounds, seed)
                require(got == exact["S"], (budget, seed, order, got))
            checks += 1
    require(checks == 504, checks)
    print(f"Checked {4*checks} seeded cases including stale and malformed routes.")
    print(f"Both tables passed {checks} unseeded cases each. Checked {labels} labels.")
    try:
        audit(wrong, truth(EDGES, 9))
    except AssertionError as exc:
        require(exc.args == (("S", 5, 4),), exc)
    else:
        raise AssertionError("Missed inadmissible root bound")
    seeded = dict(EDGES, ST=(5, 1))
    expected = truth(seeded, 9)
    audit(relaxed(seeded), expected)
    require(expected["S"] == 4, expected)
    for choices in orders:
        order = dict(zip(NODES, choices))
        require(solve(seeded, order, 9, wrong, "ST") == 5, order)
        require(solve(seeded, order, 9, relaxed(seeded), "ST") == 4, order)
        require(solve(seeded, order, 9, relaxed(seeded), "SACT") == 4, order)
    print("Caught invalid root bound. Seeded counterexample reproduced in all 24 orders.")


if __name__ == "__main__":
    main()
