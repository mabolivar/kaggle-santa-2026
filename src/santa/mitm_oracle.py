"""Meet-in-the-middle / tree-split cost oracle for single targets (prototype).

report/exactness_analysis.md §3.2.1, §6.2 experiment 1.

Oracle
------
`MitmOracle(pool, limit)` stores forward level sets for a fixed value set
(the *pool*) as sorted, unique int64 numpy arrays:

    F0 = pool
    F1 = one op on two pool values               (Planner.P)
    F2 = F1 op pool, pool op F1, x+x, x*x        (chain + self-op)
    F3 = F2 op pool, pool op F2, F1 op F1, y+y, y*y   (chain, P x P, self-op)

v in F_k means "v can be made from the pool in at most k instructions"
(an upper bound; F3 omits the diamond shape). No parent pointers are kept:
a witness for a level value is rebuilt on demand by `BudgetTable(pool, K=3)`,
which is exact for cost <= 3 and covers every shape used to build F1..F3.

`cost(t)` searches, cheapest first:
  * membership in F0..F3;
  * a tree split t = x op y, x in F_i, y in F_j, i <= j, i + j + 1 < bound,
    iterating the smaller set and looking up the inverse in the larger one
    (all four operations, both operand orders);
  * if nothing is found below the bound, residual recursion: for the values
    x of F1..F3 nearest to t, t = x + r or x - r with r = |t - x| priced the
    same way. Iterative deepening in `plan`: one residual level first; a
    second (`depth=2`, `deep_cands` nearest values) for targets above
    `deep_bits` bits or when the first gave nothing below `deep_if`.
`plan(t)` turns the best description into an expression node
(op, left, right, value) whose leaves are pool values, checks it with
`replay` and returns (tree_cost, node).

Policy
------
`solve(puzzle, time_limit)` is a v2 cheapest-next loop. Warm-up rounds are
plain v2 until the registers hold `pool_size` values (the oracle is useless
on the 1-5 starting values). Then the current register values become the
pool: they are pinned (a `PoolMachine` never evicts them; the remaining
48 - pool_size registers are scratch), the level sets are built once, and
every remaining target is priced by the oracle once (the price never changes,
since the pool is fixed). Each round every target is priced by the Planner
from the live register set and the cheaper of the two plans is emitted.
Deadlines: oracle pricing stops at `oracle_frac * time_limit` (unpriced
targets use the Planner only); plain v1 rounds after `time_limit`.
Levels: F3 is built only when time_limit >= 30 (its build takes 7-30 s);
otherwise the oracle uses F0..F2. There is no internal v2 guard: the
portfolio keeps min(policy, v2).

Measured (every 4th practice puzzle, 50 puzzles, all verified; v2 = 12,364):
time_limit=150 (F3): 10,002 at 37 s/puzzle, peak RSS 1.1 GB;
time_limit=8 (F2 only): 11,367 at 3.9 s/puzzle.
"""
from __future__ import annotations

import copy
import math
import time
from dataclasses import dataclass, field

import numpy as np

from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .p3_backward_budget import BudgetTable, _forward2, _isin, replay
from .solver import Machine, Planner

_EMPTY = np.zeros(0, dtype=np.int64)
_INF = 10**9


# --------------------------------------------------------------------------- #
# forward level sets (values only)
# --------------------------------------------------------------------------- #
def _fwd_vals(x: np.ndarray, c: np.ndarray, L: int) -> np.ndarray:
    """All legal x op c and c op x (element-wise pairs), values only."""
    out = []
    s = x + c  # <= 2e18 < 2**63
    out.append(s[s <= L])
    d = x - c
    out.append(d[d > 0])
    out.append(-d[d < 0])
    m = x <= L // c
    out.append(x[m] * c[m])
    m = x % c == 0
    out.append(x[m] // c[m])
    m = c % x == 0
    out.append(c[m] // x[m])
    return np.concatenate(out)


def _cross(X: np.ndarray, C: np.ndarray, L: int, chunk: int = 1 << 20,
           triangle: bool = False) -> list:
    """Unique chunks of X op C (if triangle: X == C and only pairs i <= j)."""
    out = []
    if len(X) == 0 or len(C) == 0:
        return out
    if triangle:
        i = 0
        while i < len(X):
            rows = max(1, chunk // max(1, len(X) - i))
            xs = X[i:i + rows]
            cs = X[i:]
            out.append(np.unique(_fwd_vals(np.repeat(xs, len(cs)), np.tile(cs, len(xs)), L)))
            i += rows
        return out
    rows = max(1, chunk // len(C))
    for i in range(0, len(X), rows):
        xs = X[i:i + rows]
        out.append(np.unique(_fwd_vals(np.repeat(xs, len(C)), np.tile(C, len(xs)), L)))
    return out


def _selfop(Y: np.ndarray, L: int) -> np.ndarray:
    sq = Y[Y <= math.isqrt(L)]
    return np.concatenate([2 * Y[Y <= L // 2], sq * sq])


def _leaves(node, acc=None) -> set:
    if acc is None:
        acc = set()
    if isinstance(node, int):
        acc.add(node)
    else:
        _leaves(node[1], acc)
        _leaves(node[2], acc)
    return acc


# --------------------------------------------------------------------------- #
# oracle
# --------------------------------------------------------------------------- #
class MitmOracle:
    def __init__(self, pool, limit: int, levels: int = 3, f3_cap: int = 150_000_000,
                 near: int = 6, depth: int = 2, max_hits: int = 8, f3f3: bool = True,
                 sub_cap: int = 4000, deep_bits: int = 52, deep_cands: int = 12,
                 deep_if: int = 11):
        t0 = time.perf_counter()
        self.pool = set(int(v) for v in pool)
        self.L = int(limit)
        self.near = near
        self.depth = depth
        self.max_hits = max_hits
        self.f3f3 = f3f3
        self.sub_cap = sub_cap
        self.deep_bits = deep_bits
        self.deep_cands = deep_cands
        self.deep_if = deep_if
        self.pl = Planner(self.pool, self.L, budget=1)
        S = np.array(sorted(self.pool), dtype=np.int64)
        F1 = np.array(sorted(self.pl.P), dtype=np.int64)
        F = [S, F1]
        if levels >= 2:
            F.append(np.unique(_forward2(F1, S, self.L)))
        if levels >= 3:
            F2 = F[2]
            est = 6 * (len(F2) * len(S) + len(F1) ** 2 // 2)
            if est <= f3_cap:
                parts = _cross(F2, S, self.L) + _cross(F1, F1, self.L, triangle=True)
                parts.append(_selfop(F2, self.L))
                F.append(np.unique(np.concatenate(parts)))
                del parts
        self.F = F
        self.tab = BudgetTable(self.pool, self.L, K=3, planner=self.pl)
        self.memo: dict = {}
        self.build_time = time.perf_counter() - t0
        self.stats = {"splits": 0, "res": 0}

    @property
    def sizes(self):
        return [len(a) for a in self.F]

    # ---- membership -------------------------------------------------- #
    def level(self, v: int) -> int:
        if v <= 0 or v > self.L:
            return _INF
        a = np.array([v], dtype=np.int64)
        for k, A in enumerate(self.F):
            if _isin(a, A)[0]:
                return k
        return _INF

    # ---- split ------------------------------------------------------- #
    def _split_pair(self, t: int, i: int, j: int, hits: list, cap: int = _INF):
        """Append (op, left, right) with t = left op right, one value from F_i, other F_j.

        cap: subtraction / x-over-y scans that would iterate more than `cap`
        values are skipped (used for residuals, where they cover all of A).
        """
        A, B, L = self.F[i], self.F[j], self.L
        same = i == j
        k = self.max_hits
        lo, hi_add = 0, np.searchsorted(A, (t // 2 + 1) if same else t)  # x < t (x <= t/2)
        # t = x + y
        xs = A[lo:hi_add]
        h = np.flatnonzero(_isin(t - xs, B))[:k]
        hits.extend(("+", int(xs[q]), int(t - xs[q])) for q in h)
        # t = y - x, y = t + x <= L
        xs = A[:np.searchsorted(A, L - t, side="right")]
        xs = xs if len(xs) <= cap else xs[:0]
        h = np.flatnonzero(_isin(t + xs, B))[:k]
        hits.extend(("-", int(t + xs[q]), int(xs[q])) for q in h)
        if not same:  # t = x - y, y = x - t
            xs = A[np.searchsorted(A, t, side="right"):]
            xs = xs if len(xs) <= cap else xs[:0]
            h = np.flatnonzero(_isin(xs - t, B))[:k]
            hits.extend(("-", int(xs[q]), int(xs[q] - t)) for q in h)
        # t = x * y
        xs = A[(A >= 2) & (A <= (math.isqrt(t) if same else t // 2))]
        xs = xs[t % xs == 0] if len(xs) else xs
        h = np.flatnonzero(_isin(t // xs, B))[:k] if len(xs) else []
        hits.extend(("*", int(xs[q]), int(t // xs[q])) for q in h)
        # t = y / x, y = t * x <= L
        xs = A[(A >= 2) & (A <= L // t)]
        h = np.flatnonzero(_isin(t * xs, B))[:k] if len(xs) else []
        hits.extend(("/", int(t * xs[q]), int(xs[q])) for q in h)
        if not same:  # t = x / y, y = x / t
            xs = A[A > t]
            xs = xs if len(xs) <= cap else xs[:0]
            xs = xs[xs % t == 0] if len(xs) else xs
            h = np.flatnonzero(_isin(xs // t, B))[:k] if len(xs) else []
            hits.extend(("/", int(xs[q]), int(xs[q] // t)) for q in h)

    def split(self, t: int, bound: int, allow33: bool = True, cap: int = _INF):
        """Best (cost_ub, desc) for t = x op y over stored levels with cost < bound."""
        nl = len(self.F)
        pairs = sorted(((i, j) for i in range(nl) for j in range(i, nl)), key=lambda p: (p[0] + p[1], p[0]))
        best = None
        for i, j in pairs:
            c = i + j + 1
            if c >= bound or (best is not None and c > best[0]):
                break
            if i == 3 and j == 3 and not allow33:
                continue
            hits: list = []
            self._split_pair(t, i, j, hits, cap)
            self.stats["splits"] += 1
            for op, a, b in hits:
                ca, cb = self.level(a), self.level(b)
                cc = ca + cb + 1
                if cc < bound and (best is None or cc < best[0]):
                    best = (cc, ("split", op, a, b))
        return best

    # ---- cost with residual recursion -------------------------------- #
    def cost(self, t: int, bound: int = _INF, depth: int | None = None, allow33: bool = True):
        """(cost_ub, desc) with cost_ub < bound, or None."""
        if depth is None:
            depth = self.depth
        key = (t, depth, allow33)
        if key in self.memo:
            c = self.memo[key]
            if c is None:  # memo of a failure under some bound: only reusable for <= bound
                pass
            elif c[0] < bound:
                return c
            else:
                return None
        k = self.level(t)
        if k < _INF:
            r = (k, ("lvl", t)) if k < bound else None
            self.memo[key] = r
            return r
        best = self.split(t, bound, allow33=allow33, cap=_INF if (allow33 or depth > 0) else self.sub_cap)
        if depth > 0:
            b = best[0] if best else bound
            cands = []
            for kx in range(1, len(self.F)):
                A = self.F[kx]
                if kx + 1 >= b:
                    break
                p = int(np.searchsorted(A, t))
                for q in range(max(0, p - self.near), min(len(A), p + self.near)):
                    x = int(A[q])
                    if x != t:
                        cands.append((abs(t - x), kx, x))
            cands.sort()
            if depth >= 2:
                cands = cands[:self.deep_cands]
            for _, kx, x in cands:
                b = best[0] if best else bound
                if kx + 1 >= b:
                    continue
                r = abs(t - x)
                kx = min(kx, self.level(x))
                sub = self.cost(r, b - kx - 1, depth - 1, allow33=False)
                self.stats["res"] += 1
                if sub is not None and kx + 1 + sub[0] < b:
                    best = (kx + 1 + sub[0], ("res", "+" if x < t else "-", x, r, sub[1]))
        self.memo[key] = best
        return best

    # ---- witness ------------------------------------------------------ #
    def _node_val(self, v: int):
        if v in self.pool:
            return v
        c, n = self.tab.cost(v)
        if n is None:
            raise ValueError(f"no level-3 witness for {v}")
        return n

    def build(self, t: int, desc):
        kind = desc[0]
        if kind == "lvl":
            return self._node_val(desc[1])
        if kind == "split":
            _, op, a, b = desc
            return (op, self._node_val(a), self._node_val(b), t)
        _, op, x, r, sub = desc
        return (op, self._node_val(x), self.build(r, sub), t)

    def plan(self, t: int, bound: int = _INF):
        """(tree_cost, node) for a verified plan cheaper than `bound`, else None."""
        t = int(t)
        # iterative deepening: one residual level first, a second one only for
        # large targets or when the first found nothing cheap
        res = self.cost(t, bound, min(1, self.depth))
        if self.depth >= 2 and (t.bit_length() > self.deep_bits or res is None or res[0] >= self.deep_if):
            r2 = self.cost(t, bound if res is None else res[0], self.depth)
            if r2 is not None:
                res = r2
        if res is None:
            return None
        node = self.build(int(t), res[1])
        c = replay(node, self.pool, self.L)
        return (c, node) if c < bound else None


def plan(t: int, S, limit: int, bound: int = _INF, oracle: MitmOracle | None = None, **kw):
    """Functional API: verified expression node for t from S cheaper than `bound`, or None."""
    if oracle is None:
        oracle = MitmOracle(S, limit, **kw)
    r = oracle.plan(t, bound)
    return None if r is None else r[1]


# --------------------------------------------------------------------------- #
# policy
# --------------------------------------------------------------------------- #
@dataclass
class PoolMachine(Machine):
    keep: set = field(default_factory=set)

    def _free_register(self, pinned: set) -> int:
        return super()._free_register(pinned | self.keep)


def _emit_safe(m: PoolMachine, node, stats: dict):
    snap = copy.deepcopy(m)
    try:
        m.emit_tree(node)
        return m
    except RuntimeError:  # not enough scratch registers: release the pool
        stats["pool_released"] = stats.get("pool_released", 0) + 1
        snap.keep = set()
        snap.emit_tree(node)
        return snap


def solve(puzzle: Puzzle, time_limit: float = 8.0, pool_size: int = 40, oracle_frac: float = 0.85,
          budget: int = 1000, score_budget: int = 300, beam: int = 3, min_remaining: int = 3,
          stats: dict | None = None, log: list | None = None, oracle_kw: dict | None = None) -> Program:
    t0 = time.perf_counter()
    end_oracle = t0 + oracle_frac * time_limit
    hard = t0 + time_limit
    if stats is None:
        stats = {}
    oracle_kw = dict(oracle_kw or {})
    oracle_kw.setdefault("levels", 3 if time_limit >= 30 else 2)  # F3 build alone takes 7-30 s
    m = PoolMachine(puzzle)
    L = puzzle.value_limit
    if max(puzzle.starting_values) < 2 and L >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    oracle = None
    tried = False
    ocache: dict[int, tuple] = {}  # t -> (cost, node) or None
    while m.remaining:
        now = time.perf_counter()
        S = m.values
        if now > hard:  # v1 logic
            pl = Planner(S, L, budget=300)
            quick = [t for t in sorted(m.remaining) if t in pl.P]
            t = quick[0] if quick else min(m.remaining)
            m = _emit_safe(m, pl.plan(t), stats)
            continue
        if (not tried and len(S) >= pool_size and len(m.remaining) >= min_remaining
                and L > 1 << 20 and now < end_oracle):
            tried = True
            order = sorted(range(len(m.regs)), key=lambda r: -m.last_use[r])
            pool = []
            for r in order:
                v = m.regs[r]
                if v is not None and m.where.get(v) == r and v not in pool:
                    pool.append(v)
                if len(pool) >= pool_size:
                    break
            oracle = MitmOracle(pool, L, **oracle_kw)
            m.keep = set(pool)
            stats["build_s"] = round(oracle.build_time, 2)
            stats["sizes"] = oracle.sizes
            stats["epoch_remaining"] = len(m.remaining)
        pl = Planner(S, L, budget=score_budget, beam=beam)
        rem = sorted(m.remaining)
        pc = {}
        for t in rem:
            n = pl.plan(t)
            pc[t] = (tree_cost(n), n)
        if oracle is not None:
            for t in rem:
                if t in ocache:
                    continue
                if time.perf_counter() > end_oracle:
                    break
                tq = time.perf_counter()
                bound = pc[t][0] if pc[t][0] > 2 else 0
                if bound <= 2:
                    continue  # Planner is cheap; leave unpriced, retry next round
                try:
                    ocache[t] = oracle.plan(t, bound)
                except ValueError:
                    ocache[t] = None
                    stats["witness_fail"] = stats.get("witness_fail", 0) + 1
                stats["oracle_s"] = stats.get("oracle_s", 0.0) + time.perf_counter() - tq
                stats["priced"] = stats.get("priced", 0) + 1
        best = None
        for t in rem:
            c, n, src = pc[t][0], pc[t][1], "planner"
            o = ocache.get(t)
            if o is not None and o[0] < c and _leaves(o[1]) <= m.where.keys():
                c, n, src = o[0], o[1], "oracle"
            if best is None or c < best[0]:
                best = (c, t, n, src)
        c, t, n, src = best
        if src == "planner" and c > 2:
            n2 = Planner(S, L, budget=budget, beam=beam).plan(t)
            if tree_cost(n2) < c:
                n = n2
        if log is not None:
            o = ocache.get(t, "unpriced")
            log.append({"t": t, "bits": round(math.log2(t), 1), "planner": pc[t][0],
                        "oracle": (None if o is None else o if o == "unpriced" else o[0]),
                        "src": src, "emitted": tree_cost(n)})
        stats[src] = stats.get(src, 0) + 1
        m = _emit_safe(m, n, stats)
        if m.keep:
            m.keep &= m.where.keys()
    return m.program
