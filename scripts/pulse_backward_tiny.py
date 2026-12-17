"""Small exact Pulse experiment under unlimited retention. Run with Python 3.10+.

This is a reference for testing pruning and joins, not a submission generator.
All costs count individual instructions. MAX_VALUE bounds the entire universe.
"""
from collections import Counter, deque
from functools import cache
from itertools import combinations, combinations_with_replacement, product

MAX_VALUE = 10
VALUES = frozenset(range(1, MAX_VALUE + 1))


@cache
def forward_results(held):
    # Independent ordered-pair interpreter for the BFS control.
    return frozenset(
        z
        for a, b in product(held, repeat=2)
        for z in (a + b, a - b, a * b, a // b if a % b == 0 else 0)
        if 0 < z <= MAX_VALUE and z not in held
    )


def distances(starts):
    dist = {starts: 0}
    todo = deque([starts])
    while todo:
        held = todo.popleft()
        for z in forward_results(held):
            child = held | {z}
            if child not in dist:
                dist[child] = dist[held] + 1
                todo.append(child)
    return dist


def producers():
    # For this reachability test, equal operand sets are interchangeable.
    table = {v: set() for v in VALUES}
    for a, b in combinations_with_replacement(sorted(VALUES), 2):
        for z in (a + b, b - a, a * b, b // a if b % a == 0 else 0):
            if z in VALUES and z not in (a, b):
                table[z].add(frozenset((a, b)))
    return {v: sorted(pairs, key=lambda p: tuple(sorted(p))) for v, pairs in table.items()}


RECIPES = producers()


@cache
def forward_table(starts, depth):
    """All nonempty demand subsets coverable by one concrete prefix, at minimum cost."""
    cost = {}
    layer = {frozenset()}
    for i in range(1, depth + 1):
        layer = {added | {z} for added in layer for z, pairs in RECIPES.items()
                 if z not in starts | added and any(p <= starts | added for p in pairs)}
        for added in layer:
            for n in range(1, i + 1):
                for subset in combinations(added, n):
                    cost.setdefault(frozenset(subset), i)
    return cost


def search(starts, goals, cap, *, join=0, rollback=False, order=False, memo=True, bound=False):
    """Return minimum writes <= cap, or None. Failure memory is local to a query."""
    if rollback and memo:
        raise ValueError("Do not cache context-dependent cuts as unconditional failures")
    table = forward_table(starts, join)
    excluded = {}
    stats = Counter()

    def visit(need, left, parent=None):
        stats["calls"] += 1
        if not need:
            return True
        if len(need) > left or excluded.get(need, -1) >= left:
            return False
        if table.get(need, cap + 1) <= left:
            stats["joins"] += 1
            return True
        if bound and left <= join:
            stats["prefix_cuts"] += 1
            return False
        stats["expanded"] += 1
        children = []
        # The last useful write may be any outstanding demand.
        for v in sorted(need):
            for pair in RECIPES[v]:
                prev = (need - {v}) | (pair - starts)
                # A prefix serving prev already serves the parent. Bypass two writes.
                if rollback and parent is not None and parent <= prev:
                    stats["rollback"] += 1
                    continue
                if order:
                    children.append(prev)
                elif visit(prev, left - 1, need):
                    return True
        if order:
            for prev in sorted(children, key=len):
                if visit(prev, left - 1, need):
                    return True
        if memo:
            excluded[need] = left
        return False

    need = goals - starts
    for budget in range(len(need), cap + 1):
        if visit(need, budget):
            return budget, stats
    return None, stats


def main():
    modes = {
        "backward": {},
        "ordered": dict(order=True),
        "join2": dict(order=True, join=2),
        "join2_bound": dict(order=True, join=2, bound=True),
        "no_memo": dict(order=True, join=2, bound=True, memo=False),
        "rollback": dict(order=True, join=2, bound=True, memo=False, rollback=True),
    }
    totals = {name: Counter() for name in modes}
    cases = 0
    for size in (1, 2):
        for s in combinations(sorted(VALUES), size):
            starts = frozenset(s)
            dist = distances(starts)
            for count in (1, 2, 3):
                for t in combinations(sorted(VALUES - starts), count):
                    goals = frozenset(t)
                    expected = min(d for pool, d in dist.items() if goals <= pool)
                    for name, options in modes.items():
                        actual, stats = search(starts, goals, MAX_VALUE - size, **options)
                        if actual != expected:
                            raise AssertionError((name, s, t, expected, actual))
                        totals[name].update(stats)
                    cases += 1
    print(f"{cases} cases, all modes matched BFS")
    for name, counts in totals.items():
        print(name, dict(counts))


if __name__ == "__main__":
    main()
