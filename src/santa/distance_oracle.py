"""Backward distance-to-starts oracle (user's idea; report/distance_oracle.md).

h(v | A) estimates how many instructions value v needs when the values A are
available (starting values, already built or already demanded values), using
fast "big" radix moves plus small corrections:

    h(v) = min over radix a of  build(a) + R_a(v)

    R_a(y) = 0                                   y in A
           = table(y)                            y one or two instructions from the starts (exact)
           = min( mul(q) + [r > 0] (1 + c(r)),               y = a*q + r
                  mul(q+1) + 1 + c(a - r) )                  y = a*(q+1) - s   (signed digit)
    mul(q) = 0 if q == 1 else R_a(q) + 1

i.e. the Horner / mixed-radix expansion of v in base a with signed digits
(carry DP over the two neighbours floor(v / a^i) and floor(v / a^i) + 1), each
nonzero digit d priced c(d) = exact 1-2 step table from the starts, else a
nested h0(d) over the small radices (starts, their one-step values, 2), whose
own untabled digits cost 3. Radix 2 with digits 1 is the binary method of
addition chains. Exact division by an available divisor is the zero-digit case.

h is a heuristic guide, NOT a lower bound: squaring (x*x), reuse of shared
intermediates and two-operand combinations of large values can make the true
distance shorter than any radix expansion. It is also not an upper bound in
general (the table prices digits from the starts only).

`DistanceOracle(starts, limit).h(v, avail)` / `.many(vals, avail)` are the fast
(numba) entry points; `h(v, available, limit)` is the one-shot convenience.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

from .p3_backward_budget import _forward2
from .solver import Planner

UNTABLED = 3          # price of a small digit outside the exact <= 2 table
BIG = 1 << 30
SMALL_N = 1 << 17


@njit(cache=True)
def _look(x, tabv, tabc):
    """Exact table cost of x (sorted tabv), or -1."""
    lo, hi = 0, len(tabv)
    while lo < hi:
        mid = (lo + hi) >> 1
        if tabv[mid] < x:
            lo = mid + 1
        else:
            hi = mid
    if lo < len(tabv) and tabv[lo] == x:
        return tabc[lo]
    return -1


@njit(cache=True)
def _base_cost(y, tabv, tabc, av):
    """0 if y in av, table cost if tabled, else -1."""
    lo, hi = 0, len(av)
    while lo < hi:
        mid = (lo + hi) >> 1
        if av[mid] < y:
            lo = mid + 1
        else:
            hi = mid
    if lo < len(av) and av[lo] == y:
        return 0
    return _look(y, tabv, tabc)


@njit(cache=True)
def _dig0(d, tabv, tabc, av):
    c = _base_cost(d, tabv, tabc, av)
    return UNTABLED if c < 0 else c


@njit(cache=True)
def _radix0(v, a, tabv, tabc, av, limit, cut):
    """R_a(v) with shallow digit prices (untabled digit = UNTABLED)."""
    # quotient chain x_0 = v, x_{i+1} = x_i // a, stop when x < a or x is cheap
    xs = np.empty(70, dtype=np.int64)
    n = 0
    x = v
    while True:
        xs[n] = x
        n += 1
        if x < a or n >= 69:
            break
        x = x // a
    # cost of x_top and x_top + 1 (leading digit)
    top = xs[n - 1]
    c_lo = _base_cost(top, tabv, tabc, av)
    if c_lo < 0:
        c_lo = BIG if top >= a else UNTABLED
    if top == 1:
        c_lo = 0     # handled by mul() below; leading 1 means "start from a"
    c_hi = _base_cost(top + 1, tabv, tabc, av)
    if top + 1 == a:
        c_hi = 0
    elif c_hi < 0:
        c_hi = UNTABLED if top + 1 < a else BIG
    for i in range(n - 2, -1, -1):
        q = xs[i + 1]
        lo_v = xs[i]
        nlo = BIG
        nhi = BIG
        for which in range(2):
            y = lo_v + which
            b = _base_cost(y, tabv, tabc, av)
            best = b if b >= 0 else BIG
            qq, r = y // a, y % a
            # qq is q or q + 1
            cq = c_lo if qq == q else c_hi
            mq = 0 if qq == 1 else cq + 1
            if r == 0:
                cand = mq
            else:
                cand = mq + 1 + _dig0(r, tabv, tabc, av)
            if cand < best:
                best = cand
            if r != 0 and qq == q and (qq + 1) * a <= limit:
                mq1 = 0 if qq + 1 == 1 else c_hi + 1
                cand = mq1 + 1 + _dig0(a - r, tabv, tabc, av)
                if cand < best:
                    best = cand
            if which == 0:
                nlo = best
            else:
                nhi = best
        c_lo, c_hi = nlo, nhi
        if c_lo > cut + 4:
            return BIG
    return c_lo


@njit(cache=True)
def _h0(v, tabv, tabc, R, rc, av, limit):
    """Shallow h over the small radices R (build costs rc)."""
    b = _base_cost(v, tabv, tabc, av)
    if b >= 0:
        return b
    best = BIG
    for j in range(len(R)):
        a = R[j]
        if a < 2:
            continue
        if a > v:
            c = rc[j] + 1 + _dig0(a - v, tabv, tabc, av)
        else:
            c = rc[j] + _radix0(v, a, tabv, tabc, av, limit, best - rc[j])
        if c < best:
            best = c
    return best


@njit(cache=True)
def _small_table(N, tabv, tabc, R, rc, limit):
    """H0[y] = shallow h0(y | no extra avail) for all y < N, bottom-up per radix."""
    H0 = np.full(N, BIG, dtype=np.int64)
    base = np.full(N, -1, dtype=np.int64)
    for i in range(len(tabv)):
        if tabv[i] < N:
            base[tabv[i]] = tabc[i]
    for y in range(1, N):
        if base[y] >= 0:
            H0[y] = base[y]
    Ra = np.empty(N + 1, dtype=np.int64)
    for j in range(len(R)):
        a = R[j]
        if a < 2 or a >= N:
            continue
        for y in range(1, min(a, N)):
            b = base[y]
            Ra[y] = b if b >= 0 else UNTABLED
            c = rc[j] + 1 + (base[a - y] if base[a - y] >= 0 else UNTABLED)
            if c < H0[y]:
                H0[y] = c
        Ra[a] = 0
        for y in range(a + 1, N + 1):
            q, r = y // a, y % a
            best = BIG if y >= N or base[y] < 0 else base[y]
            mq = 0 if q == 1 else Ra[q] + 1
            dr = 0 if r == 0 else 1 + (base[r] if base[r] >= 0 else UNTABLED)
            if mq + dr < best:
                best = mq + dr
            if r != 0 and (q + 1) * a <= limit:
                s = a - r
                c = Ra[q + 1] + 2 + (base[s] if base[s] >= 0 else UNTABLED)
                if c < best:
                    best = c
            Ra[y] = best
            if y < N and rc[j] + best < H0[y]:
                H0[y] = rc[j] + best
    return H0


@njit(cache=True)
def _dig1(d, tabv, tabc, R, rc, av, limit, H0):
    c = _base_cost(d, tabv, tabc, av)
    if c >= 0:
        return c
    if d < len(H0):
        c = H0[d]
    else:
        # large digit: per-puzzle linear fit of the shallow h0 against log2 (see DistanceOracle)
        c = int(H0[0] * 0.001 * np.log2(float(d)) + H0[1] * 0.001 + 0.5)
    return UNTABLED if c >= BIG else max(c, UNTABLED)


@njit(cache=True)
def _radix1(v, a, tabv, tabc, R, rc, av, limit, cut, H0):
    """R_a(v) with nested digit prices (untabled digit = h0)."""
    xs = np.empty(70, dtype=np.int64)
    n = 0
    x = v
    while True:
        xs[n] = x
        n += 1
        if x < a or n >= 69:
            break
        x = x // a
    top = xs[n - 1]
    if top == 1:
        c_lo = 0
    else:
        c_lo = _dig1(top, tabv, tabc, R, rc, av, limit, H0)
    if top + 1 == a:
        c_hi = 0
    else:
        c_hi = _dig1(top + 1, tabv, tabc, R, rc, av, limit, H0)
    for i in range(n - 2, -1, -1):
        q = xs[i + 1]
        lo_v = xs[i]
        nlo = BIG
        nhi = BIG
        for which in range(2):
            y = lo_v + which
            b = _base_cost(y, tabv, tabc, av)
            best = b if b >= 0 else BIG
            qq, r = y // a, y % a
            cq = c_lo if qq == q else c_hi
            mq = 0 if qq == 1 else cq + 1
            if r == 0:
                cand = mq
            else:
                cand = mq + 1 + _dig1(r, tabv, tabc, R, rc, av, limit, H0)
            if cand < best:
                best = cand
            if r != 0 and qq == q and (qq + 1) * a <= limit:
                mq1 = c_hi + 1
                cand = mq1 + 1 + _dig1(a - r, tabv, tabc, R, rc, av, limit, H0)
                if cand < best:
                    best = cand
            if which == 0:
                nlo = best
            else:
                nhi = best
        c_lo, c_hi = nlo, nhi
        if c_lo > cut + 4:
            return BIG
    return c_lo


@njit(cache=True)
def _h1(v, tabv, tabc, R, rc, av, limit, H0):
    """Full h: radices = av (cost 0) + R (cost rc); returns (cost, radix)."""
    b = _base_cost(v, tabv, tabc, av)
    if b >= 0:
        return b, 0
    best = BIG
    arg = 0
    for pass_ in range(2):
        arr = av if pass_ == 0 else R
        for jj in range(len(arr)):
            j = len(arr) - 1 - jj          # large radices first: few levels, tight bound early
            a = arr[j]
            if a < 2:
                continue
            ca = 0 if pass_ == 0 else rc[j]
            if ca >= best:
                continue
            if a <= v:
                # lower bound: one multiply per level below the leading digit
                L = 0
                x = v
                while x >= a:
                    x = x // a
                    L += 1
                if ca + L - 1 >= best:
                    continue
            if a > v:
                c = ca + 1 + _dig1(a - v, tabv, tabc, R, rc, av, limit, H0)
            else:
                c = ca + _radix1(v, a, tabv, tabc, R, rc, av, limit, best - ca, H0)
            if c < best:
                best = c
                arg = a
    return best, arg


@njit(cache=True)
def _many(vals, tabv, tabc, R, rc, av, limit, H0):
    out = np.empty(len(vals), dtype=np.int64)
    rad = np.empty(len(vals), dtype=np.int64)
    for i in range(len(vals)):
        out[i], rad[i] = _h1(vals[i], tabv, tabc, R, rc, av, limit, H0)
    return out, rad


@njit(cache=True)
def _set_cost(ds, arr, tabv, tabc, R, rc, limit, H0):
    """Σ h(d | arr values < d) for sorted ds (arr sorted, contains ds)."""
    tot = 0
    j = 0
    for i in range(len(ds)):
        d = ds[i]
        while j < len(arr) and arr[j] < d:
            j += 1
        c, _ = _h1(d, tabv, tabc, R, rc, arr[:j], limit, H0)
        tot += c
    return tot


@njit(cache=True)
def _prefix_costs(ds, arr, tabv, tabc, R, rc, limit, H0):
    """h(d | arr values < d) for each d of sorted ds (arr sorted)."""
    out = np.empty(len(ds), dtype=np.int64)
    j = 0
    for i in range(len(ds)):
        d = ds[i]
        while j < len(arr) and arr[j] < d:
            j += 1
        out[i] = _h1(d, tabv, tabc, R, rc, arr[:j], limit, H0)[0]
    return out


@njit(cache=True)
def _gain(x, ds, hbase, av, tabv, tabc, R, rc, limit, H0):
    """Σ_d max(0, h(d | av - d) - h(d | av - d + x)); hbase[i] = h(ds[i] | av - ds[i])."""
    n = len(av)
    tot = 0
    for i in range(len(ds)):
        d = ds[i]
        if d <= x or hbase[i] <= 1:
            continue
        a2 = np.empty(n + 1, dtype=np.int64)
        m = 0
        put = False
        for j in range(n):
            if not put and x < av[j]:
                a2[m] = x
                m += 1
                put = True
            if av[j] != d and av[j] != x:
                a2[m] = av[j]
                m += 1
        if not put:
            a2[m] = x
            m += 1
        c = _h1(d, tabv, tabc, R, rc, a2[:m], limit, H0)[0]
        if c < hbase[i]:
            tot += hbase[i] - c
    return tot


@njit(cache=True)
def _base_excl(ds, av, tabv, tabc, R, rc, limit, H0):
    """h(d | av - d) for each d."""
    out = np.empty(len(ds), dtype=np.int64)
    n = len(av)
    for i in range(len(ds)):
        d = ds[i]
        a2 = np.empty(n, dtype=np.int64)
        m = 0
        for j in range(n):
            if av[j] != d:
                a2[m] = av[j]
                m += 1
        out[i] = _h1(d, tabv, tabc, R, rc, a2[:m], limit, H0)[0]
    return out


class DistanceOracle:
    """Per-puzzle oracle: exact 0/1/2-step table and small radices from `starts`."""

    def __init__(self, starts, limit: int, extra_radix: bool = True):
        S0 = set(int(s) for s in starts)
        self.limit = int(limit)
        pl = Planner(S0, self.limit, budget=1)
        S_arr = np.array(sorted(S0), dtype=np.int64)
        P_arr = np.array(sorted(pl.P), dtype=np.int64)
        F2 = np.unique(_forward2(P_arr, S_arr, self.limit)) if len(P_arr) else np.zeros(0, np.int64)
        tab = {}
        for v in F2.tolist():
            if v > 0:
                tab[v] = 2
        for v in P_arr.tolist():
            tab[v] = 1
        for v in S0:
            tab[v] = 0
        ks = sorted(tab)
        self.tabv = np.array(ks, dtype=np.int64)
        self.tabc = np.array([tab[k] for k in ks], dtype=np.int64)
        self.table = tab
        # small radices: starts (0) and one-step values (1) below ~2^16, plus 2
        R = {v: 0 for v in S0 if v >= 2}
        if extra_radix:
            for v in P_arr.tolist():
                if 2 <= v < 1 << 16 and v not in R:
                    R[v] = 1
        if 2 not in R:
            R[2] = tab.get(2, UNTABLED)
        rs = sorted(R)
        self.R = np.array(rs, dtype=np.int64)
        self.rc = np.array([R[r] for r in rs], dtype=np.int64)
        self._empty = np.zeros(0, dtype=np.int64)
        N = int(min(SMALL_N, max(int(self.R.max()) + 1, 2) * 4, self.limit + 1))
        self.H0 = _small_table(N, self.tabv, self.tabc, self.R, self.rc, self.limit)
        # large digits (>= N): h0 ~ kappa*log2(d) + c0, fitted on a log-uniform sample of the
        # exact shallow h0; stored (x1000) in the unused slots H0[0], H0[1]
        rng = np.random.default_rng(12345)
        hi = max(np.log2(N) + 1, np.log2(float(self.limit)))
        xs = np.unique((2.0 ** rng.uniform(np.log2(N), hi, 160)).astype(np.int64))
        xs = xs[(xs >= N) & (xs <= self.limit)]
        ys = np.array([_h0(int(x), self.tabv, self.tabc, self.R, self.rc, self._empty, self.limit)
                       for x in xs], dtype=float)
        ok = ys < BIG
        if ok.sum() >= 5:
            k, c0 = np.polyfit(np.log2(xs[ok].astype(float)), ys[ok], 1)
        else:
            k, c0 = 2.0, 0.0
        self.kappa, self.c0 = float(k), float(c0)
        self.H0[0] = int(round(k * 1000))
        self.H0[1] = int(round(c0 * 1000))

    def avail_array(self, avail) -> np.ndarray:
        if avail is None:
            return self._empty
        return np.array(sorted(set(int(a) for a in avail)), dtype=np.int64)

    def many(self, vals, avail=None, av_arr=None):
        """h for each value; returns (costs, radices) int64 arrays."""
        av = av_arr if av_arr is not None else self.avail_array(avail)
        v = np.asarray(vals, dtype=np.int64)
        return _many(v, self.tabv, self.tabc, self.R, self.rc, av, self.limit, self.H0)

    def h(self, v: int, avail=None, av_arr=None) -> int:
        av = av_arr if av_arr is not None else self.avail_array(avail)
        return int(_h1(int(v), self.tabv, self.tabc, self.R, self.rc, av, self.limit, self.H0)[0])

    def base_excl(self, ds, av):
        return _base_excl(ds, av, self.tabv, self.tabc, self.R, self.rc, self.limit, self.H0)

    def gain(self, x, ds, hbase, av) -> int:
        """Shared-replacement gain of helper x over demands ds (see bd_dist score='share')."""
        return int(_gain(int(x), ds, hbase, av, self.tabv, self.tabc, self.R, self.rc, self.limit, self.H0))

    def prefix_costs(self, ds, arr):
        return _prefix_costs(ds, arr, self.tabv, self.tabc, self.R, self.rc, self.limit, self.H0)

    def set_cost_sorted(self, ds, arr) -> int:
        return _set_cost(ds, arr, self.tabv, self.tabc, self.R, self.rc, self.limit, self.H0)

    def set_cost(self, D, avail=()) -> int:
        """Estimate for building a whole demand set D: each d priced with the smaller
        demands (and avail) available, so radices shared by several demands are
        built once (they are themselves demands / available)."""
        ds = sorted(set(int(d) for d in D))
        base = set(int(a) for a in avail)
        tot = 0
        prev = []
        for d in ds:
            av = np.array(sorted(base.union(prev)), dtype=np.int64)
            tot += int(_h1(d, self.tabv, self.tabc, self.R, self.rc, av, self.limit, self.H0)[0])
            prev.append(d)
        return tot


def h(v: int, available, limit: int) -> int:
    """One-shot h(v | available): table and radices from `available`."""
    o = DistanceOracle(available, limit)
    return o.h(v)


def binary_cost(v: int) -> int:
    """Signed binary method (NAF) from 1: doublings + nonzero digits - 1."""
    if v <= 1:
        return 0
    naf = 0
    x = v
    while x:
        if x & 1:
            naf += 1
            x -= 2 - (x & 3)
        x >>= 1
    return v.bit_length() - 1 + naf - 1 if naf else int(math.log2(v))
