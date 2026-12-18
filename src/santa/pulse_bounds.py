"""Certified lower bounds on the number of additional helpers (plan U7).

Callbacks have the helper_pulse.decide signature bound(query, closed, remaining, limits) -> int
and return a certified lower bound on the *additional helpers* needed from the closed set
`closed` (never instructions). They are side-effect free apart from their own caches and keep
the caller's free set intact.

layers  Optimistic layers: L0 = closed; L(j) = close(L(j-1) | F(L(j-1)), free). If a goal is
        missing after a fully generated layer j, at least j+1 helpers are needed. Generation stops
        when a layer would exceed `max_pairs` pair evaluations; only fully generated layers count.
subsets Exact helper_pulse.decide subqueries (bound=None, no re-entry) on up to four goal pairs
        whose one-helper hit sets overlap least, at budgets 0..min(2, remaining). The full free set
        stays eligible for closure. Cached by (limit, closed, free, subset, budget); a timed-out
        subquery adds nothing.
both    max of the two. Bounds are never summed.
"""
from __future__ import annotations

from itertools import combinations

from .arithmetic import close, enumerate_recipes, one_step_inverse
from .pulse_types import INFEASIBLE, BudgetExceeded, Limits, Query

MAX_PAIRS = 60_000


def layers_bound(q: Query, closed: frozenset, remaining: int, limits: Limits,
                 max_pairs: int = MAX_PAIRS) -> int:
    lb = 0
    L = closed
    if q.goals <= L:
        return 0
    for j in range(1, remaining + 1):
        p = len(L)
        if p * (p + 1) // 2 > max_pairs:
            break
        limits.check()
        F = enumerate_recipes(L, q.limit).results()
        L, _ = close(L | F, q.free, q.limit)
        if not q.goals <= L:
            lb = j + 1          # missing after fully generated layer j
        else:
            break
    return lb


class SubsetBound:
    def __init__(self, n_pairs: int = 4, max_budget: int = 2, sub_seconds: float = 0.05):
        self.cache: dict = {}
        self.n_pairs = n_pairs
        self.max_budget = max_budget
        self.sub_seconds = sub_seconds

    def __call__(self, q: Query, closed: frozenset, remaining: int, limits: Limits) -> int:
        from .helper_pulse import decide
        missing = sorted(q.goals - closed)
        if len(missing) < 2:
            return 0
        # one-helper direct-hit sets per goal; pick pairs with least overlap
        hits = {t: one_step_inverse(t, closed, q.limit) for t in missing[:12]}
        pairs = sorted(combinations(hits, 2), key=lambda ab: (len(hits[ab[0]] & hits[ab[1]]), ab))
        lb = 0
        top = min(self.max_budget, remaining)
        for a, b in pairs[: self.n_pairs]:
            sub = Query(closed, q.free, frozenset((a, b)), q.limit)
            key = (q.limit, closed, q.free, sub.goals)
            excl = self.cache.get(key, -1)
            if excl < top:
                import time
                lim = Limits(deadline=min(limits.deadline, time.monotonic() + self.sub_seconds))
                d = decide(sub, top, lim)          # bound=None: no re-entry
                excl = max(excl, d.exhausted)
                if d.status == INFEASIBLE:
                    excl = top
                self.cache[key] = excl
            lb = max(lb, excl + 1)
            if lb > remaining:
                break
        return lb


def make_bound(kind: str):
    if kind == "layers":
        return layers_bound
    sb = SubsetBound()
    if kind == "subsets":
        return sb
    if kind == "both":
        def both(q, closed, remaining, limits):
            v = layers_bound(q, closed, remaining, limits)
            return v if v > remaining else max(v, sb(q, closed, remaining, limits))
        return both
    raise ValueError(kind)
