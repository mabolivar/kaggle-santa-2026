"""Adversarial and reproducible differential checks for tiny elementary paths."""
from itertools import permutations
from math import inf
from random import Random

from check_bounds import NODES, audit, check_cycle, relaxed, require, solve, truth, weight


def dominates(a, b):
    # Same vertex, additive time/cost, no mandatory visits or replenishment.
    return a[0] <= b[0] and a[1] <= b[1] and a[2] <= b[2]


def search(edges, order, budget, *, limit=None, rule=dominates, use_bound=True):
    """Return proof status and a separately replayable incumbent."""
    bounds = relaxed(edges) if use_bound else None
    labels = {v: [] for v in NODES}
    best, witness, calls = inf, None, 0

    def visit(path, cost, elapsed):
        nonlocal calls, best, witness
        if limit is not None and calls >= limit:
            return False
        calls += 1
        v = path[-1]
        if v == "T":
            if cost < best:
                best, witness = cost, path
            return True
        if bounds is not None and cost + bounds[v] >= best:
            return True
        label = (cost, elapsed, frozenset(path))
        if rule and any(rule(prev, label) for prev in labels[v]):
            return True
        labels[v].append(label)
        for w in order[v]:
            c, t = edges[v+w]
            if w not in path and elapsed + t <= budget:
                if not visit(path+w, cost+c, elapsed+t):
                    return False
        return True

    complete = visit("S", 0, 0)
    status = "optimal" if witness else "infeasible"
    return (status if complete else "unknown", best, witness)


def adjacency(edges):
    return {v: [w for u, w in edges if u == v] for v in NODES}


def check_dominance():
    # SAC reaches C earlier and cheaper, but only SBC can still visit A.
    edges = {"SA": (1, 1), "AC": (1, 1), "SB": (2, 2), "BC": (1, 1),
             "CA": (-6, 1), "AT": (4, 1)}
    order = adjacency(edges)
    require(truth(edges, 5)["S"] == 1, edges)
    require(search(edges, order, 5) == ("optimal", 1, "SBCAT"), "lost history")

    def unsafe(a, b):
        return a[0] <= b[0] and a[1] <= b[1]

    require(search(edges, order, 5, rule=unsafe)[1] == 5, "ineffective mutation")


def check_interruption():
    edges = {"ST": (9, 1), "SA": (1, 1), "AT": (1, 1)}
    order = adjacency(edges)
    require(search(edges, order, 2, limit=1) == ("unknown", inf, None), "early stop")
    require(search(edges, order, 2, limit=2) == ("unknown", 9, "ST"), "open sibling")
    require(search(edges, order, 2) == ("optimal", 2, "SAT"), "complete")
    require(search(edges, order, 0) == ("infeasible", inf, None), "exhausted")


def differential(seed=1729, count=100):
    rng = Random(seed)
    cases = 0
    for index in range(count):
        edges = {a+b: (rng.randint(-4, 9), rng.randint(1, 4))
                 for a, b in permutations(NODES, 2)
                 if a != "T" and b != "S" and rng.random() < 0.55}
        # Force a cycle even on sparse cases. Only simple paths are legal.
        edges.setdefault("AC", (1, 1))
        edges.setdefault("CA", (-2, 1))
        bounds = relaxed(edges)
        for budget in (0, 2, 5, 10):
            exact = truth(edges, budget)
            info = (seed, index, budget, edges)
            try:
                audit(bounds, exact)
            except AssertionError as exc:
                raise AssertionError(info) from exc
            target = exact["S"]
            status = "infeasible" if target == inf else "optimal"
            for variant in ("forward", "reverse", "shuffle"):
                order = adjacency(edges)
                for arcs in order.values():
                    if variant == "reverse":
                        arcs.reverse()
                    elif variant == "shuffle":
                        rng.shuffle(arcs)
                require(solve(edges, order, budget, bounds) == target, (info, order))
                for rule in (None, dominates):
                    for use_bound in (False, True):
                        got, cost, path = search(edges, order, budget, rule=rule,
                                                 use_bound=use_bound)
                        context = (info, order, bool(rule), use_bound, got, cost, path)
                        require((got, cost) == (status, target), context)
                        if path is not None:
                            c, t = weight(path, edges)
                            require(path[0] == "S" and path[-1] == "T" and
                                    len(set(path)) == len(path) and
                                    c == cost and t <= budget, context)
                        else:
                            require(target == inf, context)
                        cases += 1
    print(f"Seed {seed}, {count} cyclic graphs, {cases} comparisons passed.")


if __name__ == "__main__":
    check_cycle()
    check_dominance()
    check_interruption()
    print("Elementarity, dominance and interruption checks passed.")
    differential()
