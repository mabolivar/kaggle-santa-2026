"""Bidirectional star matching: forward star over pairs, backward star over
single values, matched early (report/star_match.md).

Forward side (frozen value set = *pool*)
----------------------------------------
    F0 = pool
    F1 = a op b, a, b in pool                      (Planner.P, with parents)
    F2 = F1 op pool (both orders), x+x, x*x        (sorted array + parent arrays)
    F3 = F2 op pool, F1 op F1, y+y, y*y            (NOT stored: streamed)

F3 is generated pair by pair inside a numba kernel and never materialised,
sorted or deduplicated. Each generated value is looked up (binary search) in
the sorted array Q of *backward* values of all targets at once; the kernel
keeps, for every q in Q, the nearest stream value below and above q together
with its parent pair. A gap of 0 is an exact match.

Backward side (one known operand per step)
------------------------------------------
An entry is (value u, target, backward cost bc, parent entry, code, operand):
"if u is available, the target costs bc more instructions". Moves from an
entry v (six inverse operations of `p3_backward_budget._bwd`, plus v/2, sqrt v):
    operand in pool   -> bc + 1
    operand in F1     -> bc + 2, then optionally the same operand again -> +1
                         (the "diamond" t = x op (x op s))
    operand = nearest F1 / F2 / F3 value x to v, u = |v - x|  -> bc + 2/3/4
The last one is the residual move of mitm_oracle; here the nearest F3 value
comes from the stream, so one forward pass serves every entry of every target.

Matching
--------
A match is an entry whose value lies in a forward level F_i; it prices the
target at bc + i. `match_all` alternates
    (a) expand the frontier entries by one backward step and test every new
        entry against the stored F0..F2 (vectorised membership), and
    (b) one F3 stream pass over the cheapest `qcap` live entries, which yields
        exact F3 matches (bc + 3) and residual entries (bc + 4),
keeping the minimum bc + i per target. An entry is dropped as soon as
bc + (lowest forward level it could still meet) >= the target's best cost
(the bidirectional stopping rule; see the report for what it does and does
not prove).

Every returned plan is rebuilt as an expression node (op, left, right, value)
with pool leaves and checked with `replay`; the returned cost is the replayed
tree cost.

Policy
------
`solve(puzzle, time_limit)` is the v2 cheapest-next loop of mitm_oracle.solve
with the StarMatcher as second pricer and periodic re-matching from the
current register values (the build is cheap, so the pool is refreshed).

Measured (every 4th practice puzzle, 50 puzzles, all verified; v2 = 12,364):
time_limit=8: 9,930 and 9,880 (two runs) at 5.2 s/puzzle; time_limit=24: 9,596
at 16.5 s/puzzle; peak RSS 0.37 GB. Held-out P[1::4]: 13,368 -> 10,463 at 8 s.
With `residual=False` (exact matches only) the gain is small: 3,013 -> 2,898
on 13 puzzles against 2,469 for the full method.
"""
from __future__ import annotations

import math
import os
import time

import numpy as np

# keep numba's cache files out of the repository (same directory as mitm_fast)
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.path.expanduser("~"), ".cache", "santa_numba"))
from numba import njit  # noqa: E402

from .cheapest_next import tree_cost  # noqa: E402
from .io import Program, Puzzle  # noqa: E402
from .mitm_oracle import PoolMachine, _emit_safe, _leaves  # noqa: E402
from .p3_backward_budget import _build, _bwd, _isin, replay  # noqa: E402
from .solver import Planner  # noqa: E402

_INF = 10**9
_BIG = np.iinfo(np.int64).max
_EMPTY = np.zeros(0, dtype=np.int64)


# --------------------------------------------------------------------------- #
# forward helpers
# --------------------------------------------------------------------------- #
def _fbuild(c: int, na, nb, v: int):
    """Forward node. code 0: a+b, 1: a-b, 2: b-a, 3: a*b, 4: a/b, 5: b/a."""
    v = int(v)
    if c == 0:
        return ("+", na, nb, v)
    if c == 1:
        return ("-", na, nb, v)
    if c == 2:
        return ("-", nb, na, v)
    if c == 3:
        return ("*", na, nb, v)
    if c == 4:
        return ("/", na, nb, v)
    return ("/", nb, na, v)


def _fwd_all(a: np.ndarray, b: np.ndarray, L: int):
    """Element-wise legal results of the six forward codes: (value, code, idx)."""
    idx = np.arange(len(a))
    vs, cs, ix = [], [], []

    def put(m, v, c):
        vs.append(v)
        cs.append(np.full(len(v), c, dtype=np.int8))
        ix.append(idx[m])

    m = a <= L - b
    put(m, a[m] + b[m], 0)
    m = a > b
    put(m, a[m] - b[m], 1)
    m = b > a
    put(m, b[m] - a[m], 2)
    m = a <= L // b
    put(m, a[m] * b[m], 3)
    m = a % b == 0
    put(m, a[m] // b[m], 4)
    m = b % a == 0
    put(m, b[m] // a[m], 5)
    return np.concatenate(vs), np.concatenate(cs), np.concatenate(ix)


# Nearest table T (one row per sorted backward value q):
#   T[p, 0:4] = gap, code, a, b of the nearest stream value <= q
#   T[p, 4:8] = the same for the nearest stream value > q
# (one 2-D array: numba passes every array argument as a struct, and nine
# separate arrays made the probe call 4x slower)
@njit(cache=True, inline="always")
def _probe(v, c, a, b, Q, T):
    n = Q.shape[0]
    base = 0
    while n > 1:  # branch-free lower bound
        half = n >> 1
        if Q[base + half - 1] < v:
            base += half
        n -= half
    lo = base + (1 if Q[base] < v else 0)
    if lo < Q.shape[0]:
        g = Q[lo] - v
        if g < T[lo, 0]:
            T[lo, 0] = g
            T[lo, 1] = c
            T[lo, 2] = a
            T[lo, 3] = b
    if lo > 0:
        g = v - Q[lo - 1]
        if g < T[lo - 1, 4]:
            T[lo - 1, 4] = g
            T[lo - 1, 5] = c
            T[lo - 1, 6] = a
            T[lo - 1, 7] = b


@njit(cache=True)
def _pairs(X, i0, i1, C, LD, tri, L, Q, T):
    """Stream X[i0:i1] op C (tri: C is X, only j >= i) into the nearest table.
    LD = L // C. Returns the number of values generated."""
    n = 0
    nC = C.shape[0]
    for i in range(i0, i1):
        x = X[i]
        for j in range(i if tri else 0, nC):
            s = C[j]
            if x <= L - s:
                _probe(x + s, 0, x, s, Q, T)
                n += 1
            if x > s:
                _probe(x - s, 1, x, s, Q, T)
                n += 1
                if np.uint64(x) % np.uint64(s) == 0:
                    _probe(x // s, 4, x, s, Q, T)
                    n += 1
            elif s > x:
                _probe(s - x, 2, x, s, Q, T)
                n += 1
                if np.uint64(s) % np.uint64(x) == 0:
                    _probe(s // x, 5, x, s, Q, T)
                    n += 1
            if x <= LD[j]:
                _probe(x * s, 3, x, s, Q, T)
                n += 1
    return n


@njit(cache=True)
def _selfops(X, L, Q, T):
    for i in range(X.shape[0]):
        x = X[i]
        if x <= L - x:
            _probe(x + x, 0, x, x, Q, T)
        if x <= L // x:
            _probe(x * x, 3, x, x, Q, T)


@njit(cache=True)
def _propagate(Q, T):
    """The nearest stream value below q[p] may be the one recorded at q[p-1]."""
    n = Q.shape[0]
    for p in range(1, n):
        if T[p - 1, 0] != _BIG:
            g = Q[p] - (Q[p - 1] - T[p - 1, 0])
            if g < T[p, 0]:
                T[p, 0] = g
                T[p, 1] = T[p - 1, 1]
                T[p, 2] = T[p - 1, 2]
                T[p, 3] = T[p - 1, 3]
    for p in range(n - 2, -1, -1):
        if T[p + 1, 4] != _BIG:
            g = (Q[p + 1] + T[p + 1, 4]) - Q[p]
            if g < T[p, 4]:
                T[p, 4] = g
                T[p, 5] = T[p + 1, 5]
                T[p, 6] = T[p + 1, 6]
                T[p, 7] = T[p + 1, 7]


def _bits(v: np.ndarray) -> np.ndarray:
    return np.log2(v.astype(np.float64) + 1.0)


# --------------------------------------------------------------------------- #
# matcher
# --------------------------------------------------------------------------- #
class StarMatcher:
    def __init__(self, pool, limit: int, *, passes: int = 3, qcap: int = 60_000,
                 roots: int = 12, f1_roots: int = 2, bpi: float = 4.5, deep0: bool = True,
                 small_passes: int = 3, residual: bool = True):
        """passes: F3 stream passes; qcap: backward values probed per pass;
        roots: residual entries kept per target and pass; f1_roots: how many of
        them also get the F1-operand star; bpi: bits removed per instruction
        (only used to rank entries)."""
        t0 = time.perf_counter()
        self.pool = set(int(v) for v in pool)
        self.L = L = int(limit)
        self.passes, self.qcap, self.nroots, self.f1_roots, self.bpi = passes, qcap, roots, f1_roots, bpi
        self.deep0 = deep0
        self.residual = residual  # False: stars + exact F0..F3 matches only (one pass)
        self.small_passes = small_passes  # passes while |F2| <= 20,000 (stream is cheap)
        self.pl = Planner(self.pool, L, budget=1)
        self.S = S = np.array(sorted(self.pool), dtype=np.int64)
        self.F1 = F1 = np.array(sorted(self.pl.P), dtype=np.int64)
        if len(F1):
            X, C = np.repeat(F1, len(S)), np.tile(S, len(F1))
            v, c, ix = _fwd_all(X, C, L)
            a, b = X[ix], C[ix]
            d = F1[F1 <= L // 2]
            sq = F1[F1 <= math.isqrt(L)]
            v = np.concatenate([v, 2 * d, sq * sq])
            c = np.concatenate([c, np.zeros(len(d), np.int8), np.full(len(sq), 3, np.int8)])
            a = np.concatenate([a, d, sq])
            b = np.concatenate([b, d, sq])
            self.F2, first = np.unique(v, return_index=True)
            self.F2c, self.F2a, self.F2b = c[first], a[first], b[first]
        else:
            self.F2 = self.F2a = self.F2b = _EMPTY
            self.F2c = np.zeros(0, np.int8)
        self._wit: list = []  # per stream pass: (sorted F3 values seen, code, a, b)
        self.build_time = time.perf_counter() - t0
        self.stats: dict = {}

    @property
    def sizes(self):
        return [len(self.S), len(self.F1), len(self.F2)]

    # ---- forward lookups ------------------------------------------------ #
    def flevel(self, x: np.ndarray) -> np.ndarray:
        lv = np.full(len(x), 99, dtype=np.int64)
        lv[_isin(x, self.F2)] = 2
        lv[_isin(x, self.F1)] = 1
        lv[_isin(x, self.S)] = 0
        return lv

    def fnode(self, v: int):
        v = int(v)
        if v in self.pool:
            return v
        n = self.pl.P.get(v)
        if n is not None:
            return n
        F2 = self.F2
        i = int(np.searchsorted(F2, v))
        if i < len(F2) and F2[i] == v:
            c, a, b = int(self.F2c[i]), int(self.F2a[i]), int(self.F2b[i])
        else:
            for xs, wc, wa, wb in self._wit:
                i = int(np.searchsorted(xs, v))
                if i < len(xs) and xs[i] == v:
                    c, a, b = int(wc[i]), int(wa[i]), int(wb[i])
                    break
            else:
                raise ValueError(f"no forward witness for {v}")
        return _fbuild(c, self.fnode(a), self.fnode(b), v)

    # ---- entry table ---------------------------------------------------- #
    def _reset(self, targets, bounds):
        self.T = [int(t) for t in targets]
        nt = len(self.T)
        self.e_val = np.array(self.T, dtype=np.int64)
        self.e_tgt = np.arange(nt, dtype=np.int64)
        self.e_bc = np.zeros(nt, dtype=np.int64)
        self.e_par = np.full(nt, -1, dtype=np.int64)
        self.e_code = np.full(nt, -1, dtype=np.int64)
        self.e_op = np.zeros(nt, dtype=np.int64)
        self.e_rm = np.zeros(nt, dtype=np.int8)  # residual move: 0 no, 1/2/3 = nearest F1/F2/F3
        self.best = np.full(nt, _INF, dtype=np.int64)  # best total cost per target
        if bounds is not None:
            for k, t in enumerate(self.T):
                self.best[k] = min(_INF, int(bounds.get(t, _INF)))
        self.best_e = np.full(nt, -1, dtype=np.int64)
        self.best_lv = np.full(nt, -1, dtype=np.int64)
        self.kinds: dict = {}  # target -> kind of the returned plan
        self._hub: list = []  # (matched forward value, target, forward level)
        self._anc: list = []  # (F3 residual anchor, target) pairs

    def _add(self, val, tgt, bc, par, code, op, extra_lv=None, rm=0):
        """Append entries that can still improve their target; test them
        against F0..F2 (or use the given level). Returns their indices."""
        keep = bc < self.best[tgt]
        if not keep.all():
            val, tgt, bc, par, code, op = val[keep], tgt[keep], bc[keep], par[keep], code[keep], op[keep]
            if extra_lv is not None:
                extra_lv = extra_lv[keep]
        n0 = len(self.e_val)
        if len(val) == 0:
            return np.arange(n0, n0)
        self.e_val = np.concatenate([self.e_val, val])
        self.e_tgt = np.concatenate([self.e_tgt, tgt])
        self.e_bc = np.concatenate([self.e_bc, bc])
        self.e_par = np.concatenate([self.e_par, par])
        self.e_code = np.concatenate([self.e_code, code])
        self.e_op = np.concatenate([self.e_op, op])
        self.e_rm = np.concatenate([self.e_rm, np.full(len(val), rm, np.int8)])
        lv = self.flevel(val)
        if extra_lv is not None:
            lv = np.minimum(lv, extra_lv)
        self._matches(np.arange(n0, n0 + len(val)), lv)
        return np.arange(n0, n0 + len(val))

    def _matches(self, idx, lv):
        hit = lv < 99
        if not hit.any():
            return
        idx, lv = idx[hit], lv[hit]
        tg = self.e_tgt[idx]
        tot = self.e_bc[idx] + lv
        if self.collect_hubs:
            self._hub.append(np.stack([self.e_val[idx], tg, lv], axis=1))
        order = np.lexsort((tot, tg))
        tg_s = tg[order]
        firsts = np.flatnonzero(np.r_[True, tg_s[1:] != tg_s[:-1]])
        for f in firsts:
            o = order[f]
            k = int(tg[o])
            if tot[o] < self.best[k]:
                self.best[k] = tot[o]
                self.best_e[k] = idx[o]
                self.best_lv[k] = lv[o]

    def _expand(self, idx, f1_idx=None):
        """One backward step from entries idx: pool operands (bc+1), v/2 and
        sqrt(v) (bc+1), and F1 operands (bc+2) for f1_idx."""
        out = []
        S, L = self.S, self.L
        if len(idx):
            v = self.e_val[idx]
            V, C, I = np.repeat(v, len(S)), np.tile(S, len(v)), np.repeat(idx, len(S))
            u, c, ix = _bwd(V, C, L)
            out.append(self._add(u, self.e_tgt[I[ix]], self.e_bc[I[ix]] + 1, I[ix], c, C[ix]))
            m = v % 2 == 0
            if m.any():
                out.append(self._add(v[m] // 2, self.e_tgt[idx[m]], self.e_bc[idx[m]] + 1, idx[m],
                                     np.full(int(m.sum()), 6), v[m] // 2))
            r = np.array([math.isqrt(int(x)) for x in v], dtype=np.int64) if len(v) <= 4096 else \
                np.rint(np.sqrt(v.astype(np.float64))).astype(np.int64)
            m = (r * r == v) & (r > 1)
            if m.any():
                out.append(self._add(r[m], self.e_tgt[idx[m]], self.e_bc[idx[m]] + 1, idx[m],
                                     np.full(int(m.sum()), 7), r[m]))
        if f1_idx is not None and len(f1_idx) and len(self.F1):
            F1 = self.F1
            v = self.e_val[f1_idx]
            V, C, I = np.repeat(v, len(F1)), np.tile(F1, len(v)), np.repeat(f1_idx, len(F1))
            u, c, ix = _bwd(V, C, L)
            ch = self._add(u, self.e_tgt[I[ix]], self.e_bc[I[ix]] + 2, I[ix], c, C[ix])
            out.append(ch)
            if len(ch):  # diamond: step again with the same (already built) operand, bc+1
                x = self.e_op[ch]
                w, c2, i2 = _bwd(self.e_val[ch], x, L)
                out.append(self._add(w, self.e_tgt[ch[i2]], self.e_bc[ch[i2]] + 1, ch[i2], c2, x[i2],
                                     extra_lv=np.where(w == x[i2], 0, 99)))  # (x op x) op x
        return np.concatenate(out) if out else np.arange(0)

    def _top(self, idx, k, extra=0.0):
        """The k entries per target with the lowest estimated total cost."""
        if len(idx) == 0:
            return idx
        score = self.e_bc[idx] + _bits(self.e_val[idx]) / self.bpi + extra
        tg = self.e_tgt[idx]
        order = np.lexsort((score, tg))
        tg_s = tg[order]
        start = np.flatnonzero(np.r_[True, tg_s[1:] != tg_s[:-1]])
        rank = np.arange(len(order)) - np.repeat(start, np.diff(np.r_[start, len(order)]))
        return idx[order[rank < k]]

    def _near_stored(self, idx):
        """Residual entries |v - x| for the nearest F1 / F2 values x (bc+2 / bc+3)."""
        out = []
        v = self.e_val[idx]
        for lvl, A in ((1, self.F1), (2, self.F2)):
            if len(A) == 0:
                continue
            p = np.searchsorted(A, v)
            m = p > 0
            x = A[p[m] - 1]
            out.append(self._add(v[m] - x, self.e_tgt[idx[m]], self.e_bc[idx[m]] + lvl + 1, idx[m],
                                 np.zeros(int(m.sum()), np.int64), x, rm=lvl))
            m = p < len(A)
            x = A[p[m]]
            mm = x > v[m]
            im = idx[m][mm]
            out.append(self._add(x[mm] - v[m][mm], self.e_tgt[im], self.e_bc[im] + lvl + 1, im,
                                 np.full(len(im), 2, np.int64), x[mm], rm=lvl))
        return np.concatenate(out) if out else np.arange(0)

    def _stream(self, idx, deadline):
        """One F3 pass over the entries idx: exact matches (bc+3) are recorded,
        residual entries |v - x| for the nearest stream values x (bc+4) are
        added. Returns (probed entries, residual entries)."""
        st = self.stats
        ts = time.perf_counter()
        idx = idx[self.e_bc[idx] + 3 < self.best[self.e_tgt[idx]]]
        if len(idx) > self.qcap:
            idx = self._top(idx, max(1, self.qcap // max(1, len(self.T))))
        if len(idx) == 0:
            return idx, idx
        Q = np.unique(self.e_val[idx])
        n = len(Q)
        T = np.zeros((n, 8), dtype=np.int64)
        T[:, 0] = _BIG
        T[:, 4] = _BIG
        S, F1, F2, L = self.S, self.F1, self.F2, self.L
        gen, done = 0, True
        LD = L // F1 if len(F1) else F1
        step = max(1, 400_000 // max(1, len(F1)))
        for i in range(0, len(F1), step):
            gen += _pairs(F1, i, min(len(F1), i + step), F1, LD, True, L, Q, T)
            if deadline is not None and time.perf_counter() > deadline:
                done = False
                break
        if done:
            _selfops(F2, L, Q, T)
            LD = L // S
            step = max(1, 400_000 // max(1, len(S)))
            for i in range(0, len(F2), step):
                gen += _pairs(F2, i, min(len(F2), i + step), S, LD, False, L, Q, T)
                if deadline is not None and time.perf_counter() > deadline:
                    done = False
                    break
        _propagate(Q, T)
        lg, lc, la, lb, hg, hc, ha, hb = (T[:, k] for k in range(8))
        st["stream_vals"] = st.get("stream_vals", 0) + gen
        st["streams"] = st.get("streams", 0) + 1
        st["stream_cut"] = st.get("stream_cut", 0) + (not done)
        st["q"] = st.get("q", 0) + n
        pos = np.searchsorted(Q, self.e_val[idx])
        v = self.e_val[idx]
        # witnesses (parent pairs) of every stream value recorded in this pass
        xs = np.concatenate([Q - np.where(lg == _BIG, 0, lg), Q + np.where(hg == _BIG, 0, hg)])
        ok = np.concatenate([lg != _BIG, hg != _BIG])
        xs, first = np.unique(xs[ok], return_index=True)
        self._wit.append((xs, np.concatenate([lc, hc])[ok][first], np.concatenate([la, ha])[ok][first],
                          np.concatenate([lb, hb])[ok][first]))
        ex = lg[pos] == 0
        if ex.any():
            self._matches(idx[ex], np.full(int(ex.sum()), 3, np.int64))
        res = []
        if not self.residual:
            st["stream_s"] = st.get("stream_s", 0.0) + time.perf_counter() - ts
            return idx, np.arange(0)
        for code, g in ((0, lg), (2, hg)):  # v = x + r (x below), v = x - r (x above)
            m = (g[pos] != _BIG) & (g[pos] > 0)
            if not m.any():
                continue
            im, r = idx[m], g[pos[m]]
            x = v[m] - r if code == 0 else v[m] + r
            res.append(self._add(r, self.e_tgt[im], self.e_bc[im] + 4, im, np.full(len(im), code, np.int64), x,
                                 rm=3))
        st["stream_s"] = st.get("stream_s", 0.0) + time.perf_counter() - ts
        return idx, (np.concatenate(res) if res else np.arange(0))

    # ---- witness -------------------------------------------------------- #
    def _node(self, e: int):
        e = int(e)
        node = self.fnode(int(self.e_val[e]))
        while self.e_par[e] >= 0:
            p = int(self.e_par[e])
            code, v = int(self.e_code[e]), int(self.e_val[p])
            if code == 6:
                node = ("+", node, node, v)
            elif code == 7:
                node = ("*", node, node, v)
            else:
                node = _build(code, node, self.fnode(int(self.e_op[e])), v)
            e = p
        return node

    # ---- main ----------------------------------------------------------- #
    def match_all(self, targets, bounds: dict | None = None, deadline: float | None = None,
                  collect_hubs: bool = False) -> dict:
        """{t: (cost, node)} for every target with a verified plan cheaper than
        bounds[t] (default: any plan). Targets without a plan are absent."""
        t0 = time.perf_counter()
        st = self.stats
        self.collect_hubs = collect_hubs
        self._reset(targets, bounds)
        self._wit = []
        cat = np.concatenate
        late = lambda: deadline is not None and time.perf_counter() > deadline
        roots = np.arange(len(self.T))
        self._matches(roots, self.flevel(self.e_val))
        e1 = self._expand(roots, f1_idx=roots)
        front = cat([roots, e1])
        if self.deep0 and not late():
            front = cat([front, self._expand(e1[self.e_bc[e1] == 1])])
        st["round0_s"] = st.get("round0_s", 0.0) + time.perf_counter() - t0
        st["round0_bc"] = np.bincount(self.e_bc, minlength=4)[:4].tolist()
        for p in range(self.passes if len(self.F2) > 20_000 else self.small_passes):
            if late() or len(front) == 0:
                break
            q, res = self._stream(front, deadline)
            if len(q) == 0:
                break
            if not self.residual:
                break
            cand = cat([res, self._near_stored(q)])
            cand = cand[self.e_bc[cand] < self.best[self.e_tgt[cand]]]
            roots = self._top(cand, self.nroots)
            if collect_hubs:  # F3 anchors of the residual entries that were kept
                k3 = roots[self.e_rm[roots] == 3]
                self._anc.append(np.stack([self.e_op[k3], self.e_tgt[k3]], axis=1))
            if late():
                break
            e1 = self._expand(roots, f1_idx=self._top(roots, self.f1_roots))
            front = cat([roots, e1])
        st["entries"] = st.get("entries", 0) + len(self.e_val)
        if collect_hubs:
            # forward values met by the backward stars of 1 / >= 2 distinct targets
            groups = [("anchor", np.concatenate(self._anc)[:, :2])] if self._anc else []
            if self._hub:
                h = np.concatenate(self._hub)
                groups += [(f"matchF{l}", h[h[:, 2] == l][:, :2]) for l in range(4)]
            for name, pairs in groups:
                if len(pairs):
                    pairs = np.unique(pairs, axis=0)
                    _, cnt = np.unique(pairs[:, 0], return_counts=True)
                    st[name + "_vals"] = st.get(name + "_vals", 0) + len(cnt)
                    st[name + "_hubs"] = st.get(name + "_hubs", 0) + int((cnt >= 2).sum())
                    st[name + "_hub_max"] = max(st.get(name + "_hub_max", 0), int(cnt.max()))
        out = {}
        for k, t in enumerate(self.T):
            if self.best_e[k] < 0:
                continue
            try:
                node = self._node(self.best_e[k])
                c = replay(node, self.pool, self.L)
            except (ValueError, RecursionError) as ex:
                st["witness_fail"] = st.get("witness_fail", 0) + 1
                continue
            if bounds is None or c < bounds.get(t, _INF):
                out[t] = (c, node)
                lv = st.setdefault("levels", {})
                lv[c] = lv.get(c, 0) + 1
                # kind: forward level of the match + residual moves on the path
                e, rms = int(self.best_e[k]), []
                while e >= 0:
                    if self.e_rm[e]:
                        rms.append(int(self.e_rm[e]))
                    e = int(self.e_par[e])
                kind = f"F{int(self.best_lv[k])}" + ("" if not rms else "+res" + "".join(str(r) for r in sorted(rms)))
                kd = st.setdefault("kinds", {})
                kd[kind] = kd.get(kind, 0) + 1
                self.kinds[t] = kind
        st["match_s"] = st.get("match_s", 0.0) + time.perf_counter() - t0
        return out


# --------------------------------------------------------------------------- #
# policy
# --------------------------------------------------------------------------- #
def _pick_pool(m: PoolMachine, pool_size: int) -> list:
    """The pool_size most recently used distinct register values."""
    pool = []
    for r in sorted(range(len(m.regs)), key=lambda r: -m.last_use[r]):
        v = m.regs[r]
        if v is not None and m.where.get(v) == r and v not in pool:
            pool.append(v)
        if len(pool) >= pool_size:
            break
    return pool


def solve(puzzle: Puzzle, time_limit: float = 8.0, pool_size: int = 40, first_pool: int = 4,
          refresh: int = 10**9, oracle_frac: float = 0.85, budget: int = 1000, score_budget: int = 300,
          beam: int = 3, min_remaining: int = 2, min_limit: int = 1 << 20,
          stats: dict | None = None, log: list | None = None, matcher_kw: dict | None = None,
          hub_stats: bool = False) -> Program:
    """v2 cheapest-next loop; targets are priced by min(Planner, StarMatcher).

    The matcher first runs when the registers hold `first_pool` values. It is
    rebuilt from the current registers (an *epoch*) whenever the targets emitted
    since the last epoch have paid for one under an even split of the remaining
    oracle time (so every round while the pool is small and epochs take
    milliseconds), or every `refresh` targets. No epoch starts after
    oracle_frac * time_limit; after time_limit the loop degrades to v1 rounds.
    """
    t0 = time.perf_counter()
    end_oracle = t0 + oracle_frac * time_limit
    hard = t0 + time_limit
    if stats is None:
        stats = {}
    matcher_kw = dict(matcher_kw or {})
    m = PoolMachine(puzzle)
    L = puzzle.value_limit
    if max(puzzle.starting_values) < 2 and L >= 2:
        one = puzzle.starting_values[0]
        m.emit("+", one, one, set())
    ocache: dict[int, tuple] = {}  # t -> (cost, node), leaves checked at use
    okind: dict[int, str] = {}
    since = 10**9  # targets emitted since the last epoch
    epoch_s = 0.0
    mstats: dict = {}
    while m.remaining:
        now = time.perf_counter()
        S = m.values
        if now > hard:  # v1 logic
            pl = Planner(S, L, budget=300)
            quick = [t for t in sorted(m.remaining) if t in pl.P]
            t = quick[0] if quick else min(m.remaining)
            m = _emit_safe(m, pl.plan(t), stats)
            continue
        pl = Planner(S, L, budget=score_budget, beam=beam)
        rem = sorted(m.remaining)
        pc = {}
        for t in rem:
            n = pl.plan(t)
            pc[t] = (tree_cost(n), n)
        cheapest = min(c for c, _ in pc.values())
        # spread the oracle time evenly over the remaining targets: an epoch is
        # due once the targets emitted since the last one have "paid" for it
        per_target = max(0.0, end_oracle - now) / len(rem)
        due = since >= refresh or since * per_target >= 1.2 * epoch_s + 0.02
        if (L > min_limit and len(S) >= first_pool and len(rem) >= min_remaining and since >= 1
                and due and cheapest > 2 and now + 1.2 * epoch_s + 0.05 < end_oracle):
            pool = _pick_pool(m, pool_size)
            pset = set(pool)
            sm = StarMatcher(pool, L, **matcher_kw)
            sm.stats = mstats
            bounds = {}
            for t in rem:
                o = ocache.get(t)
                c = pc[t][0]
                # an older plan only counts if it survives the new pin set
                if o is not None and o[0] < c and _leaves(o[1]) <= pset:
                    c = o[0]
                bounds[t] = c
            res = sm.match_all(rem, bounds=bounds, deadline=end_oracle, collect_hubs=hub_stats)
            ocache.update(res)
            okind.update(sm.kinds)
            m.keep = set(pool)
            since = 0
            epoch_s = time.perf_counter() - now
            stats["epochs"] = stats.get("epochs", 0) + 1
            stats["epoch_s"] = round(stats.get("epoch_s", 0.0) + epoch_s, 2)
            stats["sizes"] = sm.sizes
            stats["priced"] = stats.get("priced", 0) + len(rem)
            stats["improved"] = stats.get("improved", 0) + len(res)
        best = None
        for t in rem:
            c, n, src = pc[t][0], pc[t][1], "planner"
            o = ocache.get(t)
            if o is not None and o[0] < c and _leaves(o[1]) <= m.where.keys():
                c, n, src = o[0], o[1], "star"
            if best is None or c < best[0]:
                best = (c, t, n, src)
        c, t, n, src = best
        if src == "planner" and c > 2:
            n2 = Planner(S, L, budget=budget, beam=beam).plan(t)
            if tree_cost(n2) < c:
                n = n2
        if log is not None:
            o = ocache.get(t)
            log.append({"t": t, "bits": round(math.log2(t), 1), "planner": pc[t][0],
                        "star": None if o is None else o[0], "src": src, "emitted": tree_cost(n)})
        stats[src] = stats.get(src, 0) + 1
        h = stats.setdefault("cost_" + src, {})
        h[tree_cost(n)] = h.get(tree_cost(n), 0) + 1
        if src == "star":
            h = stats.setdefault("kind_star", {})
            h[okind[t]] = h.get(okind[t], 0) + 1
        m = _emit_safe(m, n, stats)
        since += 1
        if m.keep:
            m.keep &= m.where.keys()
    stats["matcher"] = mstats
    return m.program
