"""Policy P3 `p3_backward_budget`: backward budget tables (report/pulse_strategies.md §3, §4 P3).

The idea borrows the bounding phase of Lozano, Duque & Medaglia (2016): solve
the most budget-constrained problems first, store the result per budget level
and reuse it. Here a "budget level" k is a number of instructions. For the
current register value set S, `BudgetTable` answers "can value v be made from
S in at most k instructions, and how?" for k = 0, 1, 2, ..., K. Levels are
tested in increasing k, so the cheap, tightly constrained levels are filled
first and the expensive levels only run when no target is found at a lower one.

Level semantics (cost = number of instructions, ignoring the 48-register
capacity; a witness never needs more than 3 temporaries):

* level 0: v in S.                                       EXACT
* level 1: v in Planner.P (one op on two S values).      EXACT
* level 2: Planner.two_step(v).                          EXACT
  (A 2-instruction program is x = s1 op s2, v = x op s / s op x / x op x.)
* level 3: EXACT. A 3-instruction program has one of four shapes, all tested:
    chain    v = u op a,   u in F2, a in S     (B1(v) meet F2, via B2(v) meet P)
    self-op  v = y+y / y*y, y in F2
    P x P    v = x op y,   x, y in P
    diamond  v = y op x,   y = x op c, x in P, c in S or c = x
  (`_brute_force_check` in this module's __main__ compares against an
  exhaustive enumeration on small instances; additionally 9000 random legal
  3-instruction programs from real 48-value mid-solve states were all priced
  <= 3.)
* level 4: GRAMMAR-RESTRICTED search, but since level 3 is exact, any witness
  found at level 4 has exact cost 4. Shapes tested:
    chain2   v <- u <- w, u in B1(v), w in B1(u), w in F2   (B2(v) meet F2)
    P x F2   v = x op y, x in P, y in F2
    self-op  v = y+y / y*y with y of exact cost 3
    radix    v = a*q + r, v = a*(q+1) - s, a in S, c(q)+c(r) <= 2
  "Not found at level 4" therefore only means "> 4 inside this grammar".
  F2 membership comes either from an exact per-table F2 array or, in `solve`,
  from `F2Cache`, an incrementally grown superset; every F2 hit is confirmed
  exactly with two_step. With the cache, all distinct candidate hits are tried
  (no cap); the exact array path caps at 64 distinct values.
* K is capped at 4 (B1/B2 met against F0..F2 reaches no further).

`lb(v)`: returns the exact cost when known; otherwise the *admissible* bound
(level 3 exact => lb >= 4 when nothing <= 3 exists). With
`admissible=False` it returns K+1 for "not found up to K", which is only a
lower bound inside the level-4 grammar.

`solve(puzzle, K, time_limit)`: v2 (`cheapest_next.solve`) is run first so a
valid result always exists. Then a v2-style cheapest-next loop: each round the
remaining targets are priced level by level by the table; the first level that
contains a target decides the round. Among several hits at level >= 2 the tie
is broken by how many other targets' backward sets B1 u B2 (B1 incl. radix
arcs) contain the candidate value, then smaller value; level-1 hits are taken
in increasing order. If no target costs <= K, the round falls back to v2
pricing (Planner beam). Adaptive skip: after 3 consecutive rounds in which
levels >= 3 were probed without a hit, they are probed only every 3rd round
(the independent family almost never hits). Deadlines (wall clock): table
rounds until 0.80*time_limit, plain v2 rounds until 0.95*time_limit, v1 logic
afterwards. Output therefore depends on machine load. The shorter of P3 and v2
is returned, both verified with check_program.
"""
from __future__ import annotations

import math
import time

import numpy as np

from .cheapest_next import solve as v2_solve
from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .solver import Machine, Planner
from .verify import check_program

_EMPTY = np.zeros(0, dtype=np.int64)


# --------------------------------------------------------------------------- #
# vectorised helpers
# --------------------------------------------------------------------------- #
def _bwd(v: np.ndarray, a: np.ndarray, limit: int):
    """Element-wise backward predecessors u of v w.r.t. operand a.

    code 0: u = v - a   (v = u + a)       code 3: u = v / a   (v = u * a)
    code 1: u = v + a   (v = u - a)       code 4: u = v * a   (v = u / a)
    code 2: u = a - v   (v = a - u)       code 5: u = a / v   (v = a / u)

    The same six formulas are also the six forward results of (v op a), so this
    doubles as the forward expansion. Positivity, exactness and value_limit are
    enforced; products are overflow-guarded (values <= 1e18 < 2**63).
    Returns (u, code, idx) with idx indexing the input arrays.
    """
    if len(v) == 0:
        return _EMPTY, _EMPTY, _EMPTY
    idx = np.arange(len(v))
    us, cs, ix = [], [], []

    def put(m, u, c):
        us.append(u)
        cs.append(np.full(len(u), c, dtype=np.int64))
        ix.append(idx[m])

    m = v > a
    put(m, v[m] - a[m], 0)
    m = v <= limit - a
    put(m, v[m] + a[m], 1)
    m = a > v
    put(m, a[m] - v[m], 2)
    m = v % a == 0
    put(m, v[m] // a[m], 3)
    m = v <= limit // a
    put(m, v[m] * a[m], 4)
    m = a % v == 0
    put(m, a[m] // v[m], 5)
    return np.concatenate(us), np.concatenate(cs), np.concatenate(ix)


def _isin(x: np.ndarray, sorted_arr: np.ndarray) -> np.ndarray:
    if len(sorted_arr) == 0 or len(x) == 0:
        return np.zeros(len(x), dtype=bool)
    i = np.searchsorted(sorted_arr, x)
    np.minimum(i, len(sorted_arr) - 1, out=i)
    return sorted_arr[i] == x


def _forward2(P: np.ndarray, S: np.ndarray, limit: int) -> np.ndarray:
    """Unsorted F2 values reachable as x op c, c op x (x in P, c in S), x+x, x*x."""
    if len(P) == 0 or len(S) == 0:
        return _EMPTY
    X = np.repeat(P, len(S))
    C = np.tile(S, len(P))
    w, _, _ = _bwd(X, C, limit)  # the six formulas are also the six forward ops
    sq = P[P <= math.isqrt(limit)]
    return np.concatenate([w, 2 * P[P <= limit // 2], sq * sq])


class F2Cache:
    """Incrementally maintained *superset* of F2 across rounds.

    Additions are exact: new P values times S, and all P times new S values.
    Evicted values are not removed (stale entries), so every hit is confirmed
    with two_step before use. Rebuilt from scratch every `rebuild` rounds.
    """

    def __init__(self, limit: int, rebuild: int = 8):
        self.limit = limit
        self.rebuild = rebuild
        self.S: set = set()
        self.P: set = set()
        self.chunks: list[np.ndarray] = []
        self.age = 0
        self.rebuilds = 0

    def update(self, S: set, P: dict):
        newS = S - self.S
        if not self.chunks or self.age >= self.rebuild:
            Pa = np.array(sorted(P), dtype=np.int64)
            Sa = np.array(sorted(S), dtype=np.int64)
            self.chunks = [np.sort(_forward2(Pa, Sa, self.limit))]
            self.age = 0
            self.rebuilds += 1
        elif newS:
            newP = np.array([p for p in P if p not in self.P], dtype=np.int64)
            Sa = np.array(sorted(S), dtype=np.int64)
            Pa = np.array(sorted(P), dtype=np.int64)
            Na = np.array(sorted(newS), dtype=np.int64)
            d = np.concatenate([_forward2(newP, Sa, self.limit), _forward2(Pa, Na, self.limit)])
            self.chunks.append(np.sort(d))
            if len(self.chunks) > 4:
                self.chunks = [np.sort(np.concatenate(self.chunks))]
        self.age += 1
        self.S = set(S)
        self.P = set(P)

    def isin(self, x: np.ndarray) -> np.ndarray:
        out = np.zeros(len(x), dtype=bool)
        for c in self.chunks:
            out |= _isin(x, c)
        return out


def _build(code: int, u, a, v: int):
    """Forward node for v from predecessor node u and operand node a."""
    v = int(v)
    if code == 0:
        return ("+", u, a, v)
    if code == 1:
        return ("-", u, a, v)
    if code == 2:
        return ("-", a, u, v)
    if code == 3:
        return ("*", u, a, v)
    if code == 4:
        return ("/", u, a, v)
    return ("/", a, u, v)


def _val(n) -> int:
    return n if isinstance(n, int) else n[3]


def replay(node, S, limit) -> int:
    """Check a witness: leaves in S, legal ops, values match. Returns tree_cost."""
    def rec(n):
        if isinstance(n, int):
            if n not in S:
                raise ValueError(f"leaf {n} not in S")
            return n
        op, l, r, v = n
        a, b = rec(l), rec(r)
        if op == "+":
            w = a + b
        elif op == "-":
            w = a - b
        elif op == "*":
            w = a * b
        else:
            if a % b:
                raise ValueError("inexact division")
            w = a // b
        if w != v or not (0 < w <= limit) or type(v) is not int:
            raise ValueError(f"bad node {n}")
        return w

    rec(node)
    return tree_cost(node)


# --------------------------------------------------------------------------- #
# BudgetTable
# --------------------------------------------------------------------------- #
class BudgetTable:
    """Level tables C_k for register value set S (see module docstring)."""

    def __init__(self, S, limit: int, K: int = 4, planner: Planner | None = None,
                 f2cache: "F2Cache | None" = None):
        self.S = set(S)
        self.limit = int(limit)
        self.K = max(0, min(int(K), 4))
        self.pl = planner if planner is not None else Planner(self.S, limit, budget=1)
        self.S_arr = np.array(sorted(self.S), dtype=np.int64)
        self.P_arr = np.array(sorted(self.pl.P), dtype=np.int64)
        self._F2 = None
        self.f2cache = f2cache
        self.known: dict[int, tuple[int, object]] = {}  # v -> (cost, witness)
        self.gt: dict[int, int] = {}  # v -> largest k with "cost(v) > k" shown
        self._b2cache: dict[int, tuple] = {}
        self.b1all = None

    # ---- forward level F2 (lazy, only needed for level 4) ---------------- #
    @property
    def F2(self) -> np.ndarray:
        """Exact sorted F2 for this S (built from scratch; ~0.05-0.12 s at n=48)."""
        if self._F2 is None:
            P, S = self.P_arr, self.S_arr
            if len(P) == 0:
                self._F2 = _EMPTY
            else:
                self._F2 = np.sort(_forward2(P, S, self.limit))
        return self._F2

    def _f2_hits(self, x: np.ndarray) -> np.ndarray:
        """Candidate F2 members among x (superset if an incremental cache is used)."""
        if self.f2cache is not None:
            return self.f2cache.isin(x)
        return _isin(x, self.F2)

    def _first_f2(self, x: np.ndarray, tries: int = 64):
        """Indices h (in order) with x[h] in F2, confirmed exactly by two_step."""
        hit = np.flatnonzero(self._f2_hits(x))
        seen = set()
        for h in hit.tolist():
            w = int(x[h])
            if w in seen:
                continue
            seen.add(w)
            if self.low(w, 2) is not None:
                return h
            if len(seen) >= tries:
                break
        return None

    # ---- exact level <= 2 ---------------------------------------------- #
    def low(self, v: int, maxc: int = 2):
        """(cost, node) if cost(v) <= min(maxc, 2), else None. Exact."""
        if v in self.S:
            return 0, v
        if maxc >= 1 and v in self.pl.P:
            return 1, self.pl.P[v]
        if maxc >= 2:
            n = self.pl.two_step(v)
            if n is not None:
                return 2, n
        return None

    def _node_le2(self, w: int):
        r = self.low(int(w), 2)
        assert r is not None, w
        return r[1]

    def _B12(self, v: int):
        """Backward chain sets of v with S operands: B1 (u, code, a) and B2 (w, code, parent j)."""
        c = self._b2cache.get(v)
        if c is None:
            S = self.S_arr
            u, cu, iu = _bwd(np.full(len(S), v, dtype=np.int64), S, self.limit)
            au = S[iu]
            uu = np.repeat(u, len(S))
            aa = np.tile(S, len(u))
            w, cw, jw = _bwd(uu, aa, self.limit)
            c = (u, cu, au, w, cw, jw, aa)
            self._b2cache[v] = c
        return c

    # ---- level 3 (exact) ------------------------------------------------- #
    def _level3(self, v: int):
        P, S, L = self.P_arr, self.S_arr, self.limit
        u, cu, au, w, cw, jw, aa = self._B12(v)
        nS = len(S)
        # chain: u in B1(v), u in F2 via (x op c / c op x), x in P
        hit = _isin(w, P)
        if hit.any():
            h = int(np.argmax(hit))
            j = int(jw[h])
            ui = j // nS
            un = _build(int(cw[h]), self.pl.P[int(w[h])], int(aa[j]), int(u[ui]))
            return _build(int(cu[ui]), un, int(au[ui]), v)
        # chain: u = x+x or x*x
        if len(u):
            ev = (u % 2 == 0) & _isin(u // 2, P)
            r = np.rint(np.sqrt(u.astype(np.float64))).astype(np.int64)
            sq = (r * r == u) & _isin(r, P)
            for m, op, base in ((ev, "+", u // 2), (sq, "*", r)):
                if m.any():
                    h = int(np.argmax(m))
                    x = self.pl.P[int(base[h])]
                    return _build(int(cu[h]), (op, x, x, int(u[h])), int(au[h]), v)
        # self-op on an F2 value
        for ok, y, op in ((v % 2 == 0, v // 2, "+"), (math.isqrt(v) ** 2 == v, math.isqrt(v), "*")):
            if ok and y > 0:
                n = self.pl.two_step(y)
                if n is not None:
                    return (op, n, n, v)
        if len(P) == 0:
            return None
        # P x P
        y, cy, iy = _bwd(np.full(len(P), v, dtype=np.int64), P, L)
        hit = _isin(y, P)
        if hit.any():
            h = int(np.argmax(hit))
            return _build(int(cy[h]), self.pl.P[int(y[h])], self.pl.P[int(P[iy[h]])], v)
        # diamond: v = y op x, y = x op c (c in S or c = x)
        xs = P[iy]
        c, cc, ic = _bwd(y, xs, L)
        hit = _isin(c, S) | (c == xs[ic])
        if hit.any():
            h = int(np.argmax(hit))
            k = int(ic[h])
            x = int(xs[k])
            xn = self.pl.P[x]
            cn = xn if int(c[h]) == x else int(c[h])
            yn = _build(int(cc[h]), cn, xn, int(y[k]))
            return _build(int(cy[k]), yn, xn, v)
        return None

    # ---- level 4 (grammar-restricted search, exact once found) ----------- #
    def _level4(self, v: int):
        P, L = self.P_arr, self.limit
        nS = len(self.S_arr)
        u, cu, au, w, cw, jw, aa = self._B12(v)
        # chain2: B2(v) meet F2
        h = self._first_f2(w)
        if h is not None:
            j = int(jw[h])
            ui = j // nS
            un = _build(int(cw[h]), self._node_le2(int(w[h])), int(aa[j]), int(u[ui]))
            return _build(int(cu[ui]), un, int(au[ui]), v)
        # P x F2
        if len(P):
            y, cy, iy = _bwd(np.full(len(P), v, dtype=np.int64), P, L)
            h = self._first_f2(y)
            if h is not None:
                node = _build(int(cy[h]), self._node_le2(int(y[h])), self.pl.P[int(P[iy[h]])], v)
                if tree_cost(node) <= 4:
                    return node
        # radix arcs (q, r) and (q+1, s)
        for a in self.S_arr.tolist():
            if a < 2:
                continue
            q, r = divmod(v, a)
            if q < 2 or r == 0:
                continue
            for qq, rr, op in ((q, r, "+"), (q + 1, a - r, "-")):
                if a * qq > L:
                    continue
                cq = self.low(qq, 2)
                if cq is None:
                    continue
                cr = self.low(rr, 2 - cq[0])
                if cr is None:
                    continue
                node = (op, ("*", cq[1], a, a * qq), cr[1], v)
                if tree_cost(node) <= 4:
                    return node
        # self-op on an exact level-3 value
        for ok, y, op in ((v % 2 == 0, v // 2, "+"), (math.isqrt(v) ** 2 == v, math.isqrt(v), "*")):
            if ok and y > 1 and self.low(y, 2) is None:
                n = self._level3(y)
                if n is not None:
                    return (op, n, n, v)
        return None

    # ---- public API ------------------------------------------------------ #
    def at_level(self, v: int, k: int):
        """Witness if cost(v) == k exactly (levels must be probed in increasing k)."""
        v = int(v)
        if v in self.known:
            c, n = self.known[v]
            return n if c == k else None
        if self.gt.get(v, -1) >= k:
            return None
        if k > self.K:
            return None
        if k <= 2:
            r = self.low(v, k)
            node = r[1] if r is not None and r[0] == k else None
        elif k == 3:
            if self.gt.get(v, -1) < 2:
                for kk in range(3):
                    if self.at_level(v, kk) is not None:
                        return None
            node = self._level3(v)
        else:
            if self.gt.get(v, -1) < 3:
                for kk in range(4):
                    if self.at_level(v, kk) is not None:
                        return None
            node = self._level4(v)
        if node is not None:
            self.known[v] = (k, node)
        else:
            self.gt[v] = max(self.gt.get(v, -1), k)
        return node

    def cost(self, v: int):
        """(exact cost, witness) if cost(v) <= K, else (None, None)."""
        v = int(v)
        for k in range(self.K + 1):
            n = self.at_level(v, k)
            if n is not None:
                return k, n
        return None, None

    def lb(self, v: int, admissible: bool = True) -> int:
        """Lower bound on cost(v) from levels probed so far.

        admissible=True: exact cost if known, else (largest exactly-refuted
        level) + 1, where levels <= 3 are exact refutations and level 4 is not.
        admissible=False: also trusts the level-4 grammar (K+1 if not found).
        """
        v = int(v)
        if v in self.known:
            return self.known[v][0]
        g = self.gt.get(v, -1)
        if admissible:
            g = min(g, 3)
        return g + 1

    # ---- tie-break support ---------------------------------------------- #
    def set_targets(self, targets):
        """Concatenate B1 (with radix arcs) of all targets, tagged by target index."""
        S = self.S_arr
        vals, tags = [], []
        for k, t in enumerate(targets):
            u, _, _ = _bwd(np.full(len(S), t, dtype=np.int64), S, self.limit)
            big = S[(S >= 2) & (S < t)]
            q, r = t // big, t % big
            m = (q >= 2) & (r > 0)
            ext = np.concatenate([u, q[m], r[m], q[m] + 1, big[m] - r[m]])
            vals.append(ext)
            tags.append(np.full(len(ext), k, dtype=np.int64))
        self.b1all = (np.concatenate(vals) if vals else _EMPTY,
                      np.concatenate(tags) if tags else _EMPTY)

    def share_count(self, c: int, self_idx: int) -> int:
        """Number of other targets t with c in B1(t) u B2(t).

        c in B2(t) iff fwd(c) meets B1(t), where fwd(c) = {c op a, a op c : a in S}.
        """
        vals, tags = self.b1all
        S = self.S_arr
        f, _, _ = _bwd(np.full(len(S), c, dtype=np.int64), S, self.limit)
        probe = np.concatenate([f, np.array([c], dtype=np.int64)])
        hit = np.isin(vals, probe)
        ts = set(tags[hit].tolist())
        ts.discard(self_idx)
        return len(ts)


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def _prelude(m: Machine, puzzle: Puzzle):
    if max(puzzle.starting_values) < 2 and puzzle.value_limit >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())


def _finish_v1(m: Machine, limit: int, budget: int = 300):
    """v1 logic from the current machine (after the deadline)."""
    while m.remaining:
        S = m.values
        pl = Planner(S, limit, budget=budget)
        quick = [t for t in sorted(m.remaining) if t in pl.P]
        t = quick[0] if quick else min(m.remaining)
        m.emit_tree(pl.plan(t))


def _v2_round(m: Machine, pl: Planner, S: set, limit: int, budget: int, beam: int):
    """One round of v2 pricing (cheapest_next.solve loop body)."""
    best_t, best_node, best_c = None, None, None
    for t in sorted(m.remaining):
        node = pl.plan(t)
        c = tree_cost(node)
        if best_c is None or c < best_c:
            best_t, best_node, best_c = t, node, c
            if c <= 1:
                break
    if best_c > 2:
        node = Planner(S, limit, budget=budget, beam=beam).plan(best_t)
        if tree_cost(node) < best_c:
            best_node = node
    m.emit_tree(best_node)


def _p3_raw(puzzle: Puzzle, K: int, deadline: float, hard_deadline: float, stats: dict,
            budget: int = 1000, score_budget: int = 300, beam: int = 3,
            skip_after: int = 3, skip_every: int = 3) -> Program:
    m = Machine(puzzle)
    _prelude(m, puzzle)
    limit = puzzle.value_limit
    f2c = F2Cache(limit) if K >= 4 else None
    t34 = 0.0
    miss, rnd = 0, 0  # consecutive rounds where levels >= 3 found nothing
    while m.remaining:
        rnd += 1
        now = time.perf_counter()
        if now > hard_deadline:  # out of time: v1 logic for the rest
            stats["finished_v1"] = stats.get("finished_v1", 0) + len(m.remaining)
            _finish_v1(m, limit)
            break
        S = m.values
        pl = Planner(S, limit, budget=score_budget, beam=beam)
        if now > deadline:  # past the table deadline: plain v2 rounds
            stats["finished_v2"] = stats.get("finished_v2", 0) + 1
            _v2_round(m, pl, S, limit, budget, beam)
            continue
        tab = BudgetTable(S, limit, K, planner=pl, f2cache=f2c)
        rem = sorted(m.remaining)
        hits, level = [], None
        # adaptive: after `skip_after` straight misses at levels >= 3 (typical for
        # the independent family) probe them only every `skip_every` rounds
        top = tab.K if (miss < skip_after or rnd % skip_every == 0) else min(tab.K, 2)
        for k in range(top + 1):
            if k >= 3:
                t3 = time.perf_counter()
                if k == 4:
                    f2c.update(S, pl.P)
            hits = [(t, n) for t in rem if (n := tab.at_level(t, k)) is not None]
            if k >= 3:
                t34 += time.perf_counter() - t3
            if hits:
                level = k
                break
        if top < 3:
            stats["skipped"] = stats.get("skipped", 0) + 1
        elif not hits or level >= 3:  # levels >= 3 were actually probed
            miss = 0 if hits else miss + 1
        if hits:
            if len(hits) > 1 and level >= 2:
                tab.set_targets(rem)
                pos = {t: i for i, t in enumerate(rem)}
                best = max(hits, key=lambda h: (tab.share_count(h[0], pos[h[0]]), -h[0]))
                if best is not hits[0]:
                    stats["tiebreak_changed"] = stats.get("tiebreak_changed", 0) + 1
            else:
                best = hits[0]
            replay(best[1], S, limit)  # defensive: never emit an illegal witness
            stats["table"] = stats.get("table", 0) + 1
            stats[f"L{level}"] = stats.get(f"L{level}", 0) + 1
            m.emit_tree(best[1])
            continue
        if top >= 3:
            stats["fallback"] = stats.get("fallback", 0) + 1
        _v2_round(m, pl, S, limit, budget, beam)
    stats["t_levels34"] = round(t34, 3)
    if f2c is not None:
        stats["f2_rebuilds"] = f2c.rebuilds
    return m.program


def solve(puzzle: Puzzle, K: int = 4, time_limit: float = 4.0, *, adaptive: bool = True,
          compare_v2: bool = True, stats: dict | None = None) -> Program:
    """P3 with internal deadline; returns min(P3, v2) by length (both verified).

    compare_v2=False skips the internal v2 run (use it inside the portfolio,
    which already runs v2 and keeps the shortest program).
    """
    t0 = time.perf_counter()
    if stats is None:
        stats = {}
    base = None
    if compare_v2:
        try:  # v2 can raise RecursionError ("search depth cap") on odd inputs
            base = v2_solve(puzzle, budget=1000, score_budget=300, beam=3)
            check_program(puzzle, base)
            stats["v2"] = len(base)
        except RecursionError as e:
            stats["v2_crash"] = f"{type(e).__name__}: {e}"[:200]
            base = None
    t_v2 = time.perf_counter() - t0
    # table phase until 80% of the limit, then v2 rounds, v1 after 95%
    raw = None
    try:
        raw = _p3_raw(puzzle, K, t0 + 0.80 * time_limit, t0 + 0.95 * time_limit, stats,
                      skip_after=3 if adaptive else 10**9)
        check_program(puzzle, raw)
        stats["raw"] = len(raw)
    except Exception as e:  # noqa: BLE001
        stats["crash"] = f"{type(e).__name__}: {e}"[:200]
        raw = None
    stats["t_v2"] = round(t_v2, 3)
    stats["t_total"] = round(time.perf_counter() - t0, 3)
    if base is None:
        if raw is None:
            raise RuntimeError(f"{puzzle.id}: both P3 and v2 failed: {stats}")
        return raw
    if raw is not None and len(raw) < len(base):
        return raw
    return base


# --------------------------------------------------------------------------- #
# self-test: exhaustive check of levels 0..3 on small instances
# --------------------------------------------------------------------------- #
def _brute_costs(S, limit, maxk=3):
    """Exact min instruction count (<= maxk) for every reachable value, by BFS over value sets."""
    best = {v: 0 for v in S}
    frontier = {frozenset(S)}
    for k in range(1, maxk + 1):
        nxt = set()
        for st in frontier:
            vals = sorted(st)
            for i, a in enumerate(vals):
                for b in vals:
                    for w in (a + b, a - b, a * b, a // b if a % b == 0 else 0):
                        if 0 < w <= limit and w not in st:
                            best.setdefault(w, k)
                            nxt.add(st | {w})
        frontier = nxt
    return best


def _brute_force_check(trials: int = 30, seed: int = 0):
    import random
    rng = random.Random(seed)
    for _ in range(trials):
        limit = rng.choice([60, 200, 1000])
        S = set(rng.sample(range(1, 40), rng.randint(1, 3)))
        truth = _brute_costs(S, limit, 3)
        tab = BudgetTable(S, limit, K=3)
        for v in range(1, limit + 1):
            c, node = tab.cost(v)
            tc = truth.get(v)
            assert c == tc, (S, limit, v, c, tc)
            if node is not None:
                assert replay(node, S, limit) == c, (S, v, node)
        tab4 = BudgetTable(S, limit, K=4)
        for v in range(1, limit + 1):
            c, node = tab4.cost(v)
            if c is not None:
                assert replay(node, S, limit) == c and (c <= 3) == (truth.get(v) is not None)
    print("brute-force check OK")


if __name__ == "__main__":
    _brute_force_check()
