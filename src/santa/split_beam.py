"""Balanced-split constructor (report/gap_analysis.md, lever 1; results in report/split_beam.md).

Builds each target as BIG +- small, where BIG is a product A*B of two cheap values:

  * the pool V is the set of values held (capped at `K` working values, LRU eviction);
  * E1 = every one-op result over V (cost 1), E2 = every x o y with x in V, y in E1 (cost 2);
    M = V u E1 u E2 as one sorted array with per-value cost 0/1/2;
  * backward beam over residuals r (start r = t). One step replaces r by |r - e| where e is
    either a value of M near r (cost c(e) + 1) or a product A*B with A in V u E1 and B the
    neighbours of r/A in M (cost c(A) + c(B) + 2); r = e is terminal (cost c(e), or + 1 for
    a product). Rank = cost + bits(r) / beta.
  * cheapest-first target order: every remaining target is priced with a narrow beam, the
    cheapest one is re-planned with the full beam and materialised; all new values join V.

The plan is a value DAG (defs, pos) squeezed into the real 48 registers by
virtual_registers.squeeze and verified with check_program.
"""
from __future__ import annotations

import math
import time

import numpy as np

from .io import Program, Puzzle
from .verify import check_program
from .virtual_registers import squeeze

OPC = ("+", "-", "*", "/")


class Pool:
    def __init__(self, puzzle: Puzzle, K: int, sq: bool = False, ladder: bool = False, sparse: int = 0):
        """Oracle fixes (report/oracle_fixes.md), all off by default:
        sq      squares of E1 values join E2 (cost 2), square children r ~ a*a in expand, and a factor shared by
                A and B (A == B, or A is the E1 operand of B's recipe) is charged once;
        ladder  squaring ladders of the starts (s^2, s^4, s^8 ... <= limit, cost = squarings needed) join M and
                the product factors A, materialised only when used;
        sparse  while |M| <= sparse: product factors A range over all of M (not only V u E1), the recursive
                split is tried at every residual, and its factors are ranked by near-divisibility of r."""
        self.sq, self.ladder, self.sparse = sq, ladder, sparse
        self.extra: dict[int, tuple] = {}
        self.L = puzzle.value_limit
        self.K = K
        self.starts = set(puzzle.starting_values)
        self.stamp = 0
        self.V: dict[int, int] = {v: 0 for v in self.starts}   # value -> last use
        self.defs: dict[int, tuple] = {}
        self.pos: dict[int, int] = {}
        self.dirty = True
        self.ctg = None                 # None = bits(r)/beta; else a CostToGo model

    # ------------------------------------------------------------------ sets
    def build(self):
        L = self.L
        Vl = sorted(self.V)
        Vs = set(Vl)
        e1: dict[int, tuple] = {}
        for i, a in enumerate(Vl):
            for b in Vl[i:]:
                for op, x, y, v in (("+", a, b, a + b), ("-", b, a, b - a), ("*", a, b, a * b),
                                    ("/", b, a, b // a if b % a == 0 else 0),
                                    ("/", a, b, a // b if a % b == 0 else 0)):
                    if 0 < v <= L and v not in Vs and v not in e1:
                        e1[v] = (op, x, y)
        self.e1 = e1
        Va = np.array(Vl, dtype=np.int64)
        E1a = np.array(sorted(e1), dtype=np.int64)
        # E2 = x o y, x in V, y in E1
        vals, ops, xs, ys = [], [], [], []
        if len(E1a):
            for x in Vl:
                xi = np.int64(x)
                y = E1a
                s = y + xi
                m = s <= L
                vals.append(s[m]); ops.append(np.zeros(m.sum(), np.int8)); xs.append(np.full(m.sum(), x, np.int64)); ys.append(y[m])
                d = np.abs(y - xi)
                m = d > 0
                vals.append(d[m]); ops.append(np.ones(m.sum(), np.int8)); xs.append(np.full(m.sum(), x, np.int64)); ys.append(y[m])
                m = y <= L // x
                vals.append(y[m] * xi); ops.append(np.full(m.sum(), 2, np.int8)); xs.append(np.full(m.sum(), x, np.int64)); ys.append(y[m])
                m = (y % xi) == 0
                vals.append(y[m] // xi); ops.append(np.full(m.sum(), 3, np.int8)); xs.append(np.full(m.sum(), x, np.int64)); ys.append(y[m])
                m = (y < xi) & ((xi % y) == 0)
                vals.append(xi // y[m]); ops.append(np.full(m.sum(), 4, np.int8)); xs.append(np.full(m.sum(), x, np.int64)); ys.append(y[m])
            if self.sq:                # E1 o E1 squares y*y (cost 2), recipe ("*", y, y)
                m = y <= math.isqrt(L)
                vals.append(y[m] * y[m]); ops.append(np.full(m.sum(), 2, np.int8)); xs.append(y[m]); ys.append(y[m])
            E2v = np.concatenate(vals)
            E2o = np.concatenate(ops)
            E2x = np.concatenate(xs)
            E2y = np.concatenate(ys)
            E2v, k = np.unique(E2v, return_index=True)
            E2o, E2x, E2y = E2o[k], E2x[k], E2y[k]
        else:
            E2v = np.zeros(0, np.int64)
            E2o = np.zeros(0, np.int8)
            E2x = E2y = E2v
        self.E2 = (E2v, E2o, E2x, E2y)
        # squaring ladders of the starts: value -> (cost, recipe); only values not cheaper elsewhere
        self.extra = {}
        if self.ladder:
            for s0 in sorted(self.starts):
                v, c = s0, 0
                while s0 > 1 and v <= L // v:
                    v, prev = v * v, v
                    c = 0 if v in Vs else c + 1
                    if c >= 2:
                        self.extra[v] = (c, ("*", prev, prev))
        Xv = np.array(sorted(self.extra), dtype=np.int64)
        Xc = np.array([self.extra[v][0] for v in Xv.tolist()], dtype=np.int8)
        # parent: for an E2 value, its E1 operand (a factor shared with A when A == parent)
        allv = np.concatenate([Va, E1a, E2v, Xv])
        allc = np.concatenate([np.zeros(len(Va), np.int8), np.ones(len(E1a), np.int8),
                               np.full(len(E2v), 2, np.int8), Xc])
        allp = np.concatenate([np.full(len(Va) + len(E1a), -1, np.int64), E2y,
                               np.array([self.extra[v][1][1] for v in Xv.tolist()], dtype=np.int64)])
        Mv, k = np.unique(allv, return_index=True)
        self.Mv, self.Mc, self.Mp = Mv, allc[k], allp[k]
        self.Mf = Mv.astype(np.float64)
        A = np.concatenate([Va, E1a, Xv])
        Ac = np.concatenate([np.zeros(len(Va), np.int8), np.ones(len(E1a), np.int8), Xc])
        if self.sparse and len(Mv) <= self.sparse:
            A, Ac = Mv, self.Mc
        self.Av, self.Ac, self.Af = A, Ac, A.astype(np.float64)
        self.dirty = False
        self.memo = {}

    def cost(self, v: int) -> int:
        if v in self.V or v in self.defs:
            return 0
        i = int(np.searchsorted(self.Mv, v))
        if i < len(self.Mv) and int(self.Mv[i]) == v:
            return int(self.Mc[i])
        return 99

    def pair_cost(self, a: int, b: int) -> int:
        """Cost of making both factors a and b (with sq: a shared factor is charged once)."""
        ca, cb = self.cost(a), self.cost(b)
        if self.sq and ca and (a == b or self.parent(b) == a):
            return max(ca, cb)
        return ca + cb

    def parent(self, v: int) -> int:
        i = int(np.searchsorted(self.Mv, v))
        return int(self.Mp[i]) if i < len(self.Mv) and int(self.Mv[i]) == v else -1

    def is_sparse(self) -> bool:
        return bool(self.sparse) and len(self.Mv) <= self.sparse

    # --------------------------------------------------------- materialise
    def recipe(self, v: int):
        if v in self.e1:
            return self.e1[v]
        if v in self.extra:
            return self.extra[v][1]
        E2v, E2o, E2x, E2y = self.E2
        i = int(np.searchsorted(E2v, v))
        assert i < len(E2v) and int(E2v[i]) == v, v
        o, x, y = int(E2o[i]), int(E2x[i]), int(E2y[i])
        if o == 0:
            return ("+", x, y)
        if o == 1:
            return ("-", max(x, y), min(x, y))
        if o == 2:
            return ("*", x, y)
        if o == 3:
            return ("/", y, x)
        return ("/", x, y)

    def add(self, v, d, new):
        if v in self.starts or v in self.defs:
            return
        op, a, b = d
        r = {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b and a % b == 0 else -1}[op]
        assert r == v and 0 < v <= self.L, (v, d)
        self.defs[v] = d
        self.pos[v] = len(self.pos)
        new.append(v)

    def mat(self, v: int, new: list):
        """Make sure v exists (in defs or starts), adding its E1/E2 recipe."""
        if v in self.starts or v in self.defs:
            return
        d = self.recipe(v)
        self.mat(d[1], new)
        self.mat(d[2], new)
        self.add(v, d, new)

    def touch(self, vals):
        self.stamp += 1
        for v in vals:
            self.V[v] = self.stamp
        if len(self.V) > self.K:
            cand = sorted((s, v) for v, s in self.V.items() if v not in self.starts)
            for s, v in cand[: len(self.V) - self.K]:
                del self.V[v]
        self.dirty = True


def expand(pool: Pool, r: int, nsum: int = 2, nprod: int = 6, beta: float = 7.0):
    """Children of residual r: list of (dcost, r', step). step = ('s', e) or ('p', A, B)."""
    out = []
    Mv, Mc = pool.Mv, pool.Mc
    n = len(Mv)
    i = int(np.searchsorted(Mv, r))
    for j in range(max(0, i - nsum), min(n, i + nsum)):
        e = int(Mv[j])
        rr = abs(r - e)
        out.append((int(Mc[j]) + (1 if rr else 0), rr, ("s", e)))
    # products
    Af, Ac, Av = pool.Af, pool.Ac, pool.Av
    rf = float(r)
    q = rf / Af
    idx = np.searchsorted(pool.Mf, q)
    L = float(pool.L)
    best = []
    for dlt in (-1, 0):
        j = np.clip(idx + dlt, 0, n - 1)
        B = pool.Mf[j]
        P = Af * B
        res = np.abs(rf - P)
        ok = (P <= L) & (Af > 1.5) & (B > 1.5)
        c = Ac + Mc[j] + 2
        if pool.sq:                    # shared factor charged once: B == A, or A is B's E1 operand
            Bv = Mv[j]
            c = np.where((Bv == Av) | (pool.Mp[j] == Av), np.maximum(Ac, Mc[j]) + 2, c)
        sc = c + np.log2(res + 1.0) / beta
        sc[~ok] = 1e9
        k = np.argpartition(sc, min(nprod, len(sc) - 1))[:nprod] if len(sc) > nprod else np.arange(len(sc))
        for kk in k:
            if sc[kk] < 1e8:
                best.append((sc[kk], int(Av[kk]), int(Mv[j[kk]]), int(c[kk]) - 2))
    best.sort()
    seen = set()
    for _, a, b, c in best[: 2 * nprod]:
        p = a * b
        if p > pool.L or (a, b) in seen:
            continue
        seen.add((a, b))
        rr = abs(r - p)
        out.append((c + (2 if rr else 1), rr, ("p", a, b)))
    if pool.sq and r > 3:              # square children r ~ a*a, a in M near isqrt(r)
        x = math.isqrt(r)
        i = int(np.searchsorted(Mv, x))
        for j in range(max(0, i - nsum), min(n, i + nsum)):
            a = int(Mv[j])
            if a < 2 or a * a > pool.L or (a, a) in seen:
                continue
            rr = abs(r - a * a)
            out.append((int(Mc[j]) + (2 if rr else 1), rr, ("p", a, a)))
    return out


def split_options(pool: Pool, r: int, lvl: int, nq: int = 2, beta: float = 7.0):
    """Balanced split r = A*Y + c (or A*(Y+1) - c) with Y planned recursively (bootstrap)."""
    out = []
    hb = r.bit_length() / 2 + 1
    Mv, Mc = pool.Mv, pool.Mc
    hi = int(np.searchsorted(Mv, 1 << int(hb), side="right"))
    lo = int(np.searchsorted(Mv, 1 << max(1, int(hb * 0.6))))
    idx = np.arange(max(0, min(lo, hi - 8)), hi)
    if len(idx) == 0:
        return out
    if pool.is_sparse():               # rank factors by near-divisibility of r
        def key(k):
            a = int(Mv[k])
            return int(Mc[k]) + min(r % a, a - r % a).bit_length() / beta
        order = sorted(idx, key=key)[:2 * nq]
    else:
        order = sorted(idx, key=lambda k: int(Mc[k]) + (hb - int(Mv[k]).bit_length()) / beta)[:nq]
    if hi - 1 not in order:
        order.append(hi - 1)
    for k in order:
        a = int(Mv[k])
        if a < 2:
            continue
        y = r // a
        for yy in (y, y + 1):
            if yy < 2 or a * yy > pool.L:
                continue
            cy, ys = plan_target(pool, yy, width=2, depth=10, beta=beta, lvl=lvl + 1)
            if ys is None and cy:
                continue
            rr = abs(r - a * yy)
            out.append((int(Mc[k]) + cy + (2 if rr else 1), rr, ("q", a, yy, ys)))
    return out


def plan_target(pool: Pool, t: int, width: int = 8, depth: int = 10, beta: float = 7.0,
                nsum: int = 2, nprod: int = 6, lvl: int = 0, maxlvl: int = 5, mingain: float = 2.0):
    """Beam over residuals. Returns (cost, steps) with steps from t downward; last has r'=0."""
    if pool.cost(t) == 0:
        return 0, []
    key = (t, width, depth, nprod, lvl)
    if key in pool.memo:
        return pool.memo[key]
    beam = [(0.0, 0, t, ())]
    best = (10**9, None)
    for _ in range(depth):
        nxt = {}
        for _, c, r, steps in beam:
            ch = expand(pool, r, nsum, nprod, beta)
            if lvl < maxlvl and r > 1 << 12:
                gain = max((r.bit_length() - rr.bit_length()) / max(dc, 1) for dc, rr, _ in ch)
                if r == t and gain < 3 or gain < mingain or pool.is_sparse():
                    ch += split_options(pool, r, lvl, beta=beta)
            for dc, rr, st in ch:
                cc = c + dc
                if cc >= best[0]:
                    continue
                s2 = steps + ((r, rr, st),)
                if rr == 0:
                    best = (cc, s2)
                    continue
                if rr >= r or (r > 1 << 16 and st[0] != "q" and r.bit_length() - rr.bit_length() < mingain * dc):
                    continue
                sc = cc + math.log2(rr + 1) / beta if pool.ctg is None else cc
                if rr not in nxt or nxt[rr][0] > sc:
                    nxt[rr] = (sc, cc, rr, s2)
        if not nxt:
            break
        if pool.ctg is not None:                      # learned cost-to-go: score = cost + h(r)
            vals = list(nxt.values())
            h = pool.ctg.predict(pool, [x[2] for x in vals])
            nxt = {x[2]: (x[1] + float(hh), x[1], x[2], x[3]) for x, hh in zip(vals, h)}
        beam = sorted(nxt.values())[:width]
        if beam[0][0] >= best[0]:
            break
    pool.memo[key] = best
    return best


def materialise(pool: Pool, steps) -> list:
    new: list = []
    # build bottom-up: last step has rr == 0
    for r, rr, st in reversed(steps):
        if st[0] == "s":
            e = st[1]
            pool.mat(e, new)
        elif st[0] == "q":
            _, a, y, ys = st
            pool.mat(a, new)
            new += materialise(pool, ys)
            e = a * y
            pool.add(e, ("*", a, y), new)
        else:
            _, a, b = st
            pool.mat(a, new)
            pool.mat(b, new)
            e = a * b
            pool.add(e, ("*", a, b), new)
        if rr == 0:
            continue
        if r > e:
            pool.add(r, ("+", e, rr), new)
        else:
            pool.add(r, ("-", e, rr), new)
    return new


def construct(puzzle: Puzzle, K: int = 128, width: int = 8, pwidth: int = 2, depth: int = 10,
              beta: float = 7.0, stats: dict | None = None, ctg: str = "bits", samples: list | None = None,
              seed: int | None = None, sq: bool = False, ladder: bool = False, sparse: int = 0):
    pool = Pool(puzzle, K, sq=sq, ladder=ladder, sparse=sparse)
    rng = None if seed is None else __import__("random").Random(seed)
    if ctg == "learned":
        pool.ctg = CostToGo.load()
    elif ctg in ("h", "minh"):
        pool.ctg = RadixCtg(puzzle, ctg, beta)
    rem = set(puzzle.targets) - pool.starts
    while rem:
        if pool.dirty:
            pool.build()
        prices = []
        for t in sorted(rem):
            c, steps = plan_target(pool, t, width=pwidth, depth=depth, beta=beta, nprod=3)
            prices.append((c, t, steps))
        if rng is None:
            c, t, steps = min(prices, key=lambda x: (x[0], x[1]))
        else:                          # optional: random target among those within 1 instruction of the cheapest
            cmin = min(x[0] for x in prices)
            c, t, steps = rng.choice(sorted((x for x in prices if x[0] <= cmin + 1), key=lambda x: x[1]))
        if c > 1 and width > pwidth:
            c2, s2 = plan_target(pool, t, width=width, depth=depth, beta=beta)
            if s2 is not None and c2 < c:
                c, steps = c2, s2
        if steps is None:
            # bootstrap: small constants 1, 2, 4 first; then deeper search
            s0 = min(pool.starts)
            new: list = []
            for v, d in ((1, ("/", s0, s0)), (2, ("+", 1, 1)), (4, ("+", 2, 2))):
                if v not in pool.V:
                    pool.add(v, d, new)
                    new.append(v)
                    break
            if new:
                pool.touch(new)
                continue
            depth *= 2
            if depth > 80:
                raise RuntimeError(f"{puzzle.id}: no plan for {t}")
            pool.memo = {}
            continue
        if samples is not None and steps:
            # (features of each residual on the chosen path, planned instructions from it to terminal)
            rs, togo, left = [], [], c
            for r, rr, st in steps:
                rs.append(r)
                togo.append(left)
                left -= step_cost(pool, st, rr)
            F = features(pool, rs)
            samples += [(list(map(float, f)), float(y)) for f, y in zip(F, togo)]
        new = materialise(pool, steps)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
    return pool


def solve(puzzle: Puzzle, K=(128, 96), width: int = 8, pwidth: int = 2, depth: int = 10,
          beta: float = 7.0, stats: dict | None = None, ctg: str = "bits", seed: int | None = None,
          sq: bool = False, ladder: bool = False, sparse: int = 0) -> Program:
    Ks = (K,) if isinstance(K, int) else K
    best = None
    for k in Ks:
        pool = construct(puzzle, k, width, pwidth, depth, beta, ctg=ctg, seed=seed, sq=sq, ladder=ladder,
                         sparse=sparse)
        info: dict = {}
        prog = squeeze(puzzle, pool.defs, pool.pos, info)
        if stats is not None:
            stats.setdefault("runs", []).append((k, len(pool.defs), info.get("exact_fit"),
                                                 None if prog is None else len(prog)))
        if prog is None:
            continue
        check_program(puzzle, prog)
        if best is None or len(prog) < len(best):
            best = prog
        if info.get("exact_fit"):
            break                      # narrower pools are only a fallback for a non-exact squeeze
    if best is None:
        raise RuntimeError(f"{puzzle.id}: squeeze failed")
    return best


# --------------------------------------------------------------------------- #
# learned cost-to-go (report/split_beam.md, "learned cost-to-go")
# --------------------------------------------------------------------------- #
CTG_PATH = __file__.rsplit("/", 1)[0] + "/split_beam_ctg.json"
FEATS = ("one", "bits", "gapM", "costM", "gap1", "gap0", "logM", "logA", "logV", "limit",
         "popfrac", "tz", "divq", "small", "bits_logM", "bits2")


def step_cost(pool: Pool, st, rr) -> int:
    """Planned cost of one beam step (as priced in expand / split_options)."""
    if st[0] == "s":
        return pool.cost(st[1]) + (1 if rr else 0)
    if st[0] == "p":
        return pool.pair_cost(st[1], st[2]) + (2 if rr else 1)
    _, a, y, ys = st
    cy = sum(step_cost(pool, s2, r2) for _, r2, s2 in ys) if ys else 0
    return pool.cost(a) + cy + (2 if rr else 1)


def features(pool: Pool, rs) -> np.ndarray:
    """Cheap, scale-free features of residuals rs under the current pool (one row each)."""
    r = np.array(rs, dtype=np.float64)
    ri = np.array(rs, dtype=np.int64)
    b = np.log2(r + 1.0)
    out = np.zeros((len(rs), len(FEATS)))
    out[:, 0] = 1.0
    out[:, 1] = b
    gaps = []
    for Mv, Mf, Mc, flt in ((pool.Mv, pool.Mf, pool.Mc, None), (pool.Mv, pool.Mf, pool.Mc, 1), (pool.Mv, pool.Mf, pool.Mc, 0)):
        if flt is not None:
            m = Mc <= flt
            Mf, Mc = Mf[m], Mc[m]
        if len(Mf) == 0:
            gaps.append((b, np.full(len(rs), 2.0)))
            continue
        i = np.searchsorted(Mf, r)
        lo = np.clip(i - 1, 0, len(Mf) - 1)
        hi = np.clip(i, 0, len(Mf) - 1)
        dlo, dhi = np.abs(r - Mf[lo]), np.abs(Mf[hi] - r)
        j = np.where(dlo <= dhi, lo, hi)
        gaps.append((np.log2(np.minimum(dlo, dhi) + 1.0), Mc[j].astype(np.float64)))
    out[:, 2], out[:, 3] = gaps[0]
    out[:, 4] = gaps[1][0]
    out[:, 5] = gaps[2][0]
    out[:, 6] = math.log2(len(pool.Mv) + 1)
    out[:, 7] = math.log2(len(pool.Av) + 1)
    out[:, 8] = math.log2(len(pool.V) + 1)
    out[:, 9] = math.log2(pool.L)
    out[:, 10] = np.array([bin(x).count("1") / max(1, x.bit_length()) for x in rs])
    out[:, 11] = np.array([min(16, (x & -x).bit_length() - 1) if x else 0 for x in rs])
    small = np.array(sorted(v for v in pool.V if 2 < v < 1 << 24), dtype=np.int64)[-48:]
    if len(small):
        div = (ri[:, None] % small[None, :]) == 0
        lb = np.log2(small.astype(np.float64))
        best = np.where(div, lb[None, :], 0.0).max(axis=1)
        out[:, 12] = np.where(best > 0, b - best, b)            # bits of the best exact quotient
    else:
        out[:, 12] = b
    out[:, 13] = np.maximum(0.0, 16.0 - b)
    out[:, 14] = b * out[:, 6] / 20.0
    out[:, 15] = b * b / 64.0
    return out


class CostToGo:
    def __init__(self, w, mu, sd):
        self.w, self.mu, self.sd = np.array(w), np.array(mu), np.array(sd)

    _cache = None

    @classmethod
    def load(cls, path: str = CTG_PATH):
        if cls._cache is None:
            import json
            d = json.load(open(path))
            cls._cache = cls(d["w"], d["mu"], d["sd"])
        return cls._cache

    def predict(self, pool: Pool, rs) -> np.ndarray:
        X = (features(pool, rs) - self.mu) / self.sd
        X[:, 0] = 1.0
        return np.maximum(0.0, X @ self.w)


class RadixCtg:
    """Leftover estimate from the radix oracle (distance_oracle.DistanceOracle, table from the starts, pool V as
    available values): mode "h" = h(r), "minh" = min(h(r), bits(r)/beta)."""

    def __init__(self, puzzle: Puzzle, mode: str, beta: float):
        from .distance_oracle import DistanceOracle
        self.do = DistanceOracle(puzzle.starting_values, puzzle.value_limit)
        self.mode, self.beta = mode, beta

    def predict(self, pool: Pool, rs) -> np.ndarray:
        if getattr(pool, "_h_av", (None,))[0] is not pool.Mv:
            pool._h_av = (pool.Mv, np.array(sorted(pool.V), dtype=np.int64))
        h, _ = self.do.many(np.array(rs, dtype=np.int64), av_arr=pool._h_av[1])
        b = np.log2(np.array(rs, dtype=np.float64) + 1.0) / self.beta
        h = np.where(h >= 1000, b, h.astype(np.float64))
        return np.minimum(h, b) if self.mode == "minh" else h


def detlns(puzzle: Puzzle, lns_time: float = 30.0, seed: int = 0, **kw) -> Program:
    """split_beam, then value_lns.improve for a fixed `lns_time` seconds (as measured in report/split_beam.md)."""
    from .value_lns import improve
    prog = solve(puzzle, **kw)
    if lns_time > 0:
        prog = improve(puzzle, [prog], time_limit=lns_time, seed=seed)
    check_program(puzzle, prog)
    return prog
