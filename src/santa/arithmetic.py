"""Exact enumeration of one-step arithmetic over a value set, and target closure (plan U1).

For an unordered pair x <= y (x == y included) the legal results are x+y, x*y, y-x and y/x when
exact; 1 <= result <= limit. Recipes keep operand order (y-x is Recipe('-', y, x, y-x)).

  enumerate_recipes(A, limit) -> RecipeIndex   all one-step results outside A, with witnesses
  extend(index, added)        -> RecipeIndex   incremental child index (parent untouched)
  close(A, free, limit)       -> (Values, recipes)  add free values reachable in zero helpers,
                                                    witnesses in dependency order
  one_step_inverse(t, A, limit) -> set           every h with t in F(A | {h}) via h op a / a op h / h op h
"""
from __future__ import annotations

from math import isqrt
from typing import Iterable

from .pulse_types import Recipe

_OP_RANK = {"+": 0, "-": 1, "*": 2, "/": 3}


def pair_results(x: int, y: int, limit: int):
    """Legal recipes of the unordered pair {x, y} (x, y >= 1), stable order."""
    if x > y:
        x, y = y, x
    out = []
    if x <= limit - y:
        out.append(Recipe("+", x, y, x + y))
    if y > x:
        out.append(Recipe("-", y, x, y - x))
    if x <= limit // y:
        out.append(Recipe("*", x, y, x * y))
    if y % x == 0:
        q = y // x
        if q <= limit:
            out.append(Recipe("/", y, x, q))
    return out


def _key(r: Recipe):
    return (r.result, _OP_RANK[r.op], r.left, r.right)


class RecipeIndex:
    """Immutable-by-convention map result -> sorted tuple of witness recipes, for results not
    in `pool`. Counters: pair_evals (unordered pairs evaluated to build this index)."""

    __slots__ = ("pool", "limit", "by_result", "pair_evals")

    def __init__(self, pool: frozenset, limit: int, by_result: dict, pair_evals: int):
        self.pool = pool
        self.limit = limit
        self.by_result = by_result
        self.pair_evals = pair_evals

    def results(self) -> frozenset:
        return frozenset(self.by_result)

    def witness(self, v: int) -> Recipe:
        return self.by_result[v][0]

    def __len__(self):
        return len(self.by_result)

    def approx_bytes(self) -> int:
        return 120 * len(self.by_result) + 90 * sum(len(w) for w in self.by_result.values())


def enumerate_recipes(A: Iterable[int], limit: int) -> RecipeIndex:
    pool = frozenset(A)
    vals = sorted(pool)
    acc: dict[int, list] = {}
    evals = 0
    for i, x in enumerate(vals):
        for y in vals[i:]:
            evals += 1
            for r in pair_results(x, y, limit):
                if r.result not in pool:
                    acc.setdefault(r.result, []).append(r)
    by = {v: tuple(sorted(rs, key=_key)) for v, rs in acc.items()}
    return RecipeIndex(pool, limit, by, evals)


def extend(index: RecipeIndex, added: Iterable[int]) -> RecipeIndex:
    """Child index for pool | added. Inherits the parent's results, drops newly held values and
    pairs each new value with the grown pool (itself included). The parent is not mutated."""
    new = sorted(set(added) - index.pool)
    if not new:
        return index
    pool = index.pool | frozenset(new)
    limit = index.limit
    by = {v: ws for v, ws in index.by_result.items() if v not in pool}
    acc: dict[int, list] = {}
    evals = 0
    newset = set(new)
    for x in new:
        for y in pool:
            if y in newset and y < x:      # pair of two new values counted once
                continue
            evals += 1
            for r in pair_results(x, y, limit):
                if r.result not in pool:
                    acc.setdefault(r.result, []).append(r)
    for v, rs in acc.items():
        old = by.get(v, ())
        by[v] = tuple(sorted(set(old) | set(rs), key=_key))
    return RecipeIndex(pool, limit, by, evals)


def make_value(x: int, y: int, op: str):
    """Value of x op y or None if illegal (non-positive, inexact). Limit not checked."""
    if op == "+":
        return x + y
    if op == "-":
        return x - y if x > y else None
    if op == "*":
        return x * y
    if y and x % y == 0:
        return x // y
    return None


def produce(t: int, A, limit: int):
    """A stable witness Recipe of t from two members of A, or None. O(|A|) via inverses."""
    best = None
    for a in A:
        # a + b = t
        b = t - a
        if b >= 1 and b in A:
            r = Recipe("+", min(a, b), max(a, b), t)
            best = r if best is None or _key(r) < _key(best) else best
        # a - b = t  (b = a - t)
        b = a - t
        if b >= 1 and b in A:
            r = Recipe("-", a, b, t)
            best = r if best is None or _key(r) < _key(best) else best
        # a * b = t
        if t % a == 0:
            b = t // a
            if b in A:
                r = Recipe("*", min(a, b), max(a, b), t)
                best = r if best is None or _key(r) < _key(best) else best
        # a / b = t  (b = a / t)
        if a % t == 0:
            b = a // t
            if b in A:
                r = Recipe("/", a, b, t)
                best = r if best is None or _key(r) < _key(best) else best
    return best


def close(A: Iterable[int], free: Iterable[int], limit: int):
    """Add every value of `free` reachable from A by zero-helper steps, until stable.

    Returns (closed Values, recipes in dependency order). Uses the inverse test per missing free
    value (O(|free| * |A|) per round) and, after the first round, only pairs that involve a value
    added in the previous round. Exact: no partial index is involved."""
    have = set(A)
    missing = set(free) - have
    recipes = []
    if not missing:
        return frozenset(have), ()
    # first round: inverse test for every missing free value
    frontier = []
    for t in sorted(missing):
        r = produce(t, have, limit)
        if r is not None:
            frontier.append(r)
    # Values in the same round are independent of each other; add them, then iterate
    while frontier:
        for r in frontier:
            have.add(r.result)
            missing.discard(r.result)
            recipes.append(r)
        if not missing:
            break
        new = [r.result for r in frontier]
        found = {}
        for x in new:
            for t in missing:
                if t in found:
                    continue
                # does t come from x op a with a in have (a may be x or another new value)?
                r = _with(t, x, have)
                if r is not None:
                    found[t] = r
        frontier = [found[t] for t in sorted(found)]
    return frozenset(have), tuple(recipes)


def _with(t: int, x: int, have) -> Recipe | None:
    """A recipe of t using x as one operand and a member of `have` as the other."""
    cands = []
    b = t - x
    if b >= 1 and b in have:
        cands.append(Recipe("+", min(x, b), max(x, b), t))
    b = x - t
    if b >= 1 and b in have:
        cands.append(Recipe("-", x, b, t))
    b = x + t
    if b in have:
        cands.append(Recipe("-", b, x, t))
    if t % x == 0 and (t // x) in have:
        b = t // x
        cands.append(Recipe("*", min(x, b), max(x, b), t))
    if x % t == 0 and (x // t) in have:
        cands.append(Recipe("/", x, x // t, t))
    b = x * t
    if b in have:
        cands.append(Recipe("/", b, x, t))
    if not cands:
        return None
    return min(cands, key=_key)


def one_step_inverse(t: int, A, limit: int) -> set:
    """Every positive h <= limit, h not in A, such that t = h op a, a op h (a in A) or h op h.

    Complete for 'h directly produces t' (any first goal produced after adding h does so)."""
    out = set()
    for a in A:
        for h in (t - a, a - t, t + a):
            if 1 <= h <= limit:
                out.add(h)
        if t % a == 0:
            out.add(t // a)
        if t * a <= limit:
            out.add(t * a)
        if a % t == 0:
            out.add(a // t)
    if t % 2 == 0:
        out.add(t // 2)
    r = isqrt(t)
    if r * r == t:
        out.add(r)
    # h / h = 1 and h - h = 0: t == 1 is producible from any held value, no helper needed
    out.difference_update(A)
    out.discard(0)
    return out


def in_F(h: int, A, limit: int) -> Recipe | None:
    """Witness that h is a one-step result over A (h not in A), else None."""
    if h in A or not (1 <= h <= limit):
        return None
    return produce(h, A, limit)
