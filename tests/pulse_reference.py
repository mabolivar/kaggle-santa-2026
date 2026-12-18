"""Independent, deliberately naive references for the Pulse tests (plan U1, V1, V2).

Nothing here imports santa.arithmetic: the arithmetic is re-derived from ordered pairs with the
calculator's own rules, so the production enumerator is checked against an independent model.
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
from itertools import product


def calc(op, a, b):
    """Calculator semantics (santa.verify): None when the result is illegal (limit not applied)."""
    if op == "+":
        v = a + b
    elif op == "-":
        v = a - b
    elif op == "*":
        v = a * b
    else:
        if a % b:
            return None
        v = a // b
    return v if v > 0 else None


def ordered_moves(A, limit):
    """{result: set of (op, a, b)} over ordered pairs of A, results outside A."""
    out = {}
    for a, b in product(A, repeat=2):
        for op in "+-*/":
            v = calc(op, a, b)
            if v is not None and v <= limit and v not in A:
                out.setdefault(v, set()).add((op, a, b))
    return out


def relaxed_helpers(S, T, limit, contract=True, max_depth=8, goals=None):
    """Minimum helper count (Appendix A style BFS over closed sets); None if unreachable.

    T is the free set closed at no helper cost; `goals` (default T) must end up held."""
    S, T = frozenset(S), frozenset(T)
    G = T if goals is None else frozenset(goals)
    moves = lambda A: frozenset(ordered_moves(A, limit))  # noqa: E731
    moves = lru_cache(maxsize=None)(moves)

    def cl(A):
        if contract:
            while True:
                hits = moves(A) & T
                if not hits:
                    break
                A = A | hits
        return A

    level = {cl(S)}
    seen = set(level)
    depth = 0
    while level and depth <= max_depth:
        if any(G <= A for A in level):
            return depth
        level = {cl(A | {z}) for A in level for z in moves(A)} - seen
        seen.update(level)
        depth += 1
    return None


def relaxed_writes(S, T, limit, max_depth=10):
    """Minimum number of writes (no contraction): BFS over value sets."""
    d = relaxed_helpers(S, T, limit, contract=False, max_depth=max_depth)
    return d


def physical_min_writes(regs, goal_regs, hits_needed, limit, max_len=6, goal_values=None):
    """Brute-force physical BFS on a tiny register file.

    regs: tuple of initial register values (None = empty). goal_regs: dict slot -> value required
    at the end. hits_needed: values that must be written at least once. goal_values: optional
    {value: multiplicity} that must be held in distinct registers at the end (any slots; the
    renaming contract). Returns the minimum program length or None if > max_len."""
    from collections import Counter
    gv = Counter(goal_values or {})
    n = len(regs)
    start = (tuple(regs), frozenset())
    need = frozenset(hits_needed)

    def done(state):
        r, h = state
        if not (need <= h and all(r[s] == v for s, v in goal_regs.items())):
            return False
        held = Counter(x for x in r if x is not None)
        return all(held[v] >= m for v, m in gv.items())

    if done(start):
        return 0
    q = deque([(start, 0)])
    seen = {start}
    while q:
        (r, h), d = q.popleft()
        if d >= max_len:
            continue
        for i, j, k in product(range(n), repeat=3):
            if r[i] is None or r[j] is None:
                continue
            for op in "+-*/":
                v = calc(op, r[i], r[j])
                if v is None or v > limit:
                    continue
                nr = list(r)
                nr[k] = v
                st = (tuple(nr), (h | {v}) & need)
                if st in seen:
                    continue
                if done(st):
                    return d + 1
                seen.add(st)
                q.append((st, d + 1))
    return None
