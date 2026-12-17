"""Exact helper decision oracle in the unlimited-register relaxation (plan U2).

decide(query, k, limits, *, bound=None, first_helper=None) -> Decision

Is every goal reachable from `query.starts` with at most k paid helpers, where values of
`query.free` are closed for free (each still costs its own write)?  Budgets 0..k are explored in
order (iterative deepening); the answer is

  feasible    with a replayable witness (recipes, dependency order) using h <= k helpers;
              helper_lb = h when all budgets < h were excluded (then h is optimal)
  infeasible  every budget 0..k completely excluded (exhausted = k, helper_lb = k + 1)
  unknown     interrupted; exhausted / helper_lb keep the last fully excluded budget

Completeness. A closed node branches on every one-step helper (all of F(A)). The two deepest
levels are specialised but remain complete:
  * last helper (budget 1): the first free value produced after adding h is a direct result of
    h, so h is in Inv(t, A) for some missing free t (arithmetic.one_step_inverse). Only those
    candidates are tested.
  * budget 2: for every first helper h1 (all of F(A)) the second helper must be in Inv(t, A1);
    candidates split into (i) direct-hit helpers of the parent, combined with h1 through cross
    pairs only, (ii) results new in F(A1), (iii) helpers that hit a goal only via h1's values.
Failure records are cached per closed set (largest excluded budget), never for interrupted or
restricted searches.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from .arithmetic import close, enumerate_recipes, extend, one_step_inverse, pair_results
from .pulse_types import (FEASIBLE, INFEASIBLE, RELAXED, RESTRICTED_CHILD, UNKNOWN, BudgetExceeded,
                          Decision, Limits, Query, Recipe)

BoundFn = Callable[[Query, frozenset, int, Limits], int]


class _Found(Exception):
    def __init__(self, recipes):
        self.recipes = recipes


class _Search:
    def __init__(self, q: Query, limits: Limits, bound: Optional[BoundFn], cache: dict,
                 union_inverse: bool = True):
        self.q = q
        self.lim = limits
        self.bound = bound
        self.cache = cache            # closed frozenset -> largest excluded budget
        self.union_inverse = union_inverse
        self.stats = {"nodes": 0, "closures": 0, "cache_hits": 0, "bound_cuts": 0,
                      "level2_pairs": 0, "cross_checks": 0}

    # ---------------------------------------------------------------- helpers
    def _close(self, A, extra=()):
        self.stats["closures"] += 1
        return close(set(A) | set(extra), self.q.free, self.q.limit)

    def _bound_cut(self, A, b) -> bool:
        if self.bound is None:
            return False
        lb = self.bound(self.q, A, b, self.lim)
        if lb > b:
            self.stats["bound_cuts"] += 1
            return True
        return False

    def _direct_hits(self, A, idx):
        """{h in F(A): set of missing free values h produces directly} for helpers with hits."""
        out = {}
        F = idx.by_result
        for t in self.q.free - A:
            for h in one_step_inverse(t, A, self.q.limit):
                if h in F:
                    out.setdefault(h, set()).add(t)
        return out

    # ---------------------------------------------------------------- search
    def visit(self, A: frozenset, b: int, idx=None) -> None:
        """A closed. Raise _Found(recipes) if goals reachable within b helpers, else return
        (complete exclusion of budget b). BudgetExceeded propagates (-> unknown)."""
        q = self.q
        if q.goals <= A:
            raise _Found(())
        if b == 0:
            return
        if self.cache.get(A, -1) >= b:
            self.stats["cache_hits"] += 1
            return
        self.lim.tick()
        self.stats["nodes"] += 1
        if self._bound_cut(A, b):
            return
        if idx is None or idx.pool != A:
            idx = enumerate_recipes(A, q.limit) if idx is None else extend(idx, A - idx.pool)
        if b == 1:
            self._level1(A, idx)
        elif b == 2:
            self._level2(A, idx)
        else:
            for h in self._order(A, idx):
                self.lim.tick()
                A1, recs = self._close(A, (h,))
                try:
                    self.visit(A1, b - 1, idx)
                except _Found as f:
                    raise _Found((idx.witness(h),) + recs + f.recipes)
        self.cache[A] = max(self.cache.get(A, -1), b)

    def _order(self, A, idx):
        hits = self._direct_hits(A, idx)
        return sorted(idx.by_result, key=lambda h: (-len(hits.get(h, ())), h))

    def _level1(self, A, idx):
        for h, ts in sorted(self._direct_hits(A, idx).items(), key=lambda kv: (-len(kv[1]), kv[0])):
            self.lim.tick()
            A1, recs = self._close(A, (h,))
            if self.q.goals <= A1:
                raise _Found((idx.witness(h),) + recs)

    def _level2(self, A, idx):
        q, lim = self.q, self.q.limit
        F = idx.by_result
        hits = self._direct_hits(A, idx)
        # closure gains of direct-hit helpers (others gain nothing alone)
        gain = {}
        for h in sorted(hits):
            self.lim.tick()
            A1, recs = self._close(A, (h,))
            if q.goals <= A1:
                raise _Found((idx.witness(h),) + recs)
            gain[h] = (frozenset(A1 - A), recs)
        C0 = sorted(gain)
        missing_free = q.free - A
        if self.union_inverse:
            # full parent inverse union: every h that directly produces a missing free value
            # with an operand from A (or h op h); with inv1 (operands from h1's delta) this covers
            # every first hit after adding a second helper, so no per-result scan is needed
            inv0 = set()
            for t in missing_free:
                inv0 |= one_step_inverse(t, A, lim)
        else:
            inv0 = set(hits)  # legacy: subset of F; the _inv_any scan restores completeness
        for h1 in sorted(F, key=lambda h: (h not in gain, h)):
            self.lim.tick()
            self.stats["level2_pairs"] += 1
            if h1 in gain:
                d1, recs1 = gain[h1]
            else:
                d1, recs1 = frozenset((h1,)), ()
            A1 = A | d1
            M1 = q.goals - A1
            mf1 = missing_free - A1
            w1 = (idx.witness(h1),) + recs1
            # (i) parent direct-hit helpers combined through cross pairs
            for c in C0:
                if c in A1 or (h1 in gain and c <= h1):
                    continue
                dc, recsc = gain[c]
                self.stats["cross_checks"] += 1
                self.lim.tick()
                cross = False
                for x in d1:
                    for y in dc:
                        for r in pair_results(x, y, lim):
                            if r.result in mf1 and r.result not in dc:
                                cross = True
                                break
                        if cross:
                            break
                    if cross:
                        break
                if not cross:
                    if M1 <= dc:
                        raise _Found(w1 + (idx.witness(c),) + tuple(r for r in recsc
                                                                     if r.result not in A1))
                    continue
                A2, recs2 = self._close(A1, (c,))
                if q.goals <= A2:
                    raise _Found(w1 + (idx.witness(c),) + recs2)
            # (ii) + (iii): candidates that need a value of d1
            extra = {}
            inv1 = set()
            for t in mf1:
                inv1 |= one_step_inverse(t, d1, lim)
            for x in d1:
                for y in A1:
                    for r in pair_results(x, y, lim):
                        v = r.result
                        if v in A1 or v in F:
                            continue
                        if v in inv0 or v in inv1 or (not self.union_inverse
                                                      and v in _inv_any(mf1, A1, v, lim)):
                            extra.setdefault(v, r)
            for v in inv1:
                if v in F and v not in A1 and v not in gain:
                    extra.setdefault(v, F[v][0])
            for c in sorted(extra):
                A2, recs2 = self._close(A1, (c,))
                if q.goals <= A2:
                    raise _Found(w1 + (extra[c],) + recs2)


def _inv_any(mf, A1, v, lim):
    """Return {v} if v directly produces some value of mf from A1 | {v}, else empty."""
    for t in mf:
        if t == v + v or t == v * v:
            return (v,)
        for a in (t - v, v - t, t + v):
            if a in A1:
                return (v,)
        if t % v == 0 and (t // v) in A1:
            return (v,)
        if v % t == 0 and (v // t) in A1:
            return (v,)
        if v * t in A1:
            return (v,)
    return ()


def decide(query: Query, k: int, limits: Limits | None = None, *, bound: BoundFn | None = None,
           first_helper: int | None = None, cache: dict | None = None,
           union_inverse: bool = True) -> Decision:
    """See module docstring. `cache` (optional) persists failure records across calls; records
    are keyed by (free, goals, limit) and the closed set, so one dict may be shared safely
    across different queries. Restricted (first_helper) runs never read or write it."""
    limits = limits or Limits()
    t0 = time.monotonic()
    restricted = first_helper is not None
    scope = RESTRICTED_CHILD if restricted else RELAXED
    if cache is None or restricted:
        cache = {}
    # failure records are only valid for identical (free, goals, limit): bind them to that key
    # so a dict shared across different queries can never produce a false exclusion
    qcache = cache.setdefault(("query", query.free, query.goals, query.limit), {})
    s = _Search(query, limits, bound, qcache, union_inverse)
    exhausted = -1
    try:
        A, pre = close(query.starts, query.free, query.limit)
        if restricted:
            idx = enumerate_recipes(A, query.limit)
            if query.goals <= A or first_helper not in idx.by_result:
                return Decision(UNKNOWN, scope, k, None, (), -1,
                                f"first_helper {first_helper} not a helper of the root", s.stats)
            A1, recs = close(A | {first_helper}, query.free, query.limit)
            pre = pre + (idx.witness(first_helper),) + recs
            A = A1
            k_child = k - 1
        else:
            k_child = k
        for b in range(0, k_child + 1):
            s.visit(A, b)
            exhausted = b
        st = dict(s.stats, seconds=round(time.monotonic() - t0, 4))
        if restricted:
            return Decision(INFEASIBLE, scope, k, None, (), -1,
                            f"restricted to first helper {first_helper}: budgets <= {k} excluded",
                            st)
        return Decision(INFEASIBLE, scope, k, k + 1, (), exhausted,
                        f"budgets 0..{k} completely excluded", st)
    except _Found as f:
        recs = tuple(pre) + tuple(f.recipes)
        h = sum(1 for r in recs if r.result not in query.free)
        st = dict(s.stats, seconds=round(time.monotonic() - t0, 4))
        if restricted:
            return Decision(FEASIBLE, scope, k, None, recs, -1,
                            f"restricted to first helper {first_helper}", st)
        lb = h if exhausted == h - 1 else (exhausted + 1 if exhausted >= 0 else None)
        return Decision(FEASIBLE, scope, k, lb, recs, exhausted, f"witness with {h} helpers", st)
    except BudgetExceeded as e:
        st = dict(s.stats, seconds=round(time.monotonic() - t0, 4))
        lb = None if restricted else (exhausted + 1 if exhausted >= 0 else None)
        return Decision(UNKNOWN, scope, k, lb, (), -1 if restricted else exhausted,
                        f"interrupted ({e}) after exhausting budget {exhausted}", st)


def min_helpers(query: Query, k_max: int, limits: Limits | None = None, **kw) -> Decision:
    """Optimisation wrapper: the iterative deepening in decide already returns the minimum."""
    return decide(query, k_max, limits, **kw)
