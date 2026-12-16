"""Backward demand search ranked by the distance-to-starts oracle (report/distance_oracle.md).

A copy of `bd_mitm.backward` / `_reduce` in which the bit-length progress
φ(x) = max(0, bits(x) - θ) is replaced by the oracle estimate
h(x | starts + demands smaller than x) (`distance_oracle.DistanceOracle`):

* ``score="ratio"``:  (h(v) - Σ h(fresh)) / (cost + xw·#small fresh)   (progress per instruction)
* ``score="add"``:    h(v) - Σ h(fresh) - cost - xw·#small fresh        (A*-style: g + h decrease)
* ``score="phi"``:    the original φ score (for checking the copy reproduces bd_mitm)

The stop rule is unchanged (all demands <= θ bits); the residual demands, PLAN
fallbacks and just-in-time operands are completed by `bd_mitm.complete`.

`beam_backward` runs a small beam over demand sets: f = g + w·H(D), g = backward
instructions so far, H(D) = Σ_d h(d | starts + smaller demands) (radices that are
themselves demands are shared, i.e. paid once). States are deduplicated by the
demand set; the `top` terminal states with the best f are completed.

`solve(puzzle, ...)` returns the shortest verified program of bd_search plus the
beams (h and bits cost-to-go) and, optionally, greedy / shared-replacement runs.
Measured (report/distance_oracle.md): the beam helps, h as cost-to-go does not beat
the cheap bits control out of sample; h as the greedy rank is worse than φ.
"""
from __future__ import annotations

import time

import numpy as np

from . import bd_mitm
from .bd_mitm import complete
from .distance_oracle import DistanceOracle
from .io import Program, Puzzle
from .verify import check_program


TIE_EPS = 0.01


def _bits(x):
    return x.bit_length()


class _H:
    """h(x | starts + pool) with the pool given per call (batched)."""

    def __init__(self, p):
        self.o = DistanceOracle(p.starting_values, p.value_limit)
        self.starts = set(p.starting_values)

    def tau(self, theta):
        """h level of a theta-bit value (per-puzzle fit of h0 against log2)."""
        return self.o.kappa * theta + self.o.c0

    def batch(self, xs, pool_arr):
        if not xs:
            return {}
        c, _ = self.o.many(xs, av_arr=pool_arr)
        return dict(zip(xs, c.tolist()))



def set_cost(H, D, starts, cache=None):
    """Σ_d h(d | starts + demands < d): radices that are demands are paid once.

    cache: optional dict (d, demands below d) -> h, shared between beam states."""
    allv = sorted(set(starts).union(D))
    ds = [d for d in allv if d not in starts]
    if cache is None:
        return int(H.o.set_cost_sorted(np.array(ds, dtype=np.int64), np.array(allv, dtype=np.int64)))
    keys = []
    miss = []
    below = []
    j = 0
    for d in ds:
        while allv[j] < d:
            j += 1
        k = (d, tuple(allv[:j]))
        keys.append(k)
        if k not in cache:
            miss.append(d)
    if miss:
        c = H.o.prefix_costs(np.array(miss, dtype=np.int64), np.array(allv, dtype=np.int64))
        mk = {d: int(x) for d, x in zip(miss, c.tolist())}
        for k in keys:
            if k[0] in mk:
                cache[k] = mk[k[0]]
    del below
    return sum(cache[k] for k in keys)


def _cands(v, D, starts, limit, cap, theta, H, xw, score, jq=0):
    """All scored reductions of demand v: list of (score, new, trace, cost)."""
    pool = sorted(u for u in (D | starts) if u < v)
    ps = set(pool)
    for a in pool:
        if a * 2 > v:
            break
        if (v - a) in ps:
            return [(1e9, [], [(v, "+", v - a, a)], 1)]
    for a in pool:
        if a < 2 or a * a > v:
            continue
        if v % a == 0 and (v // a) in ps:
            return [(1e9, [], [(v, "*", v // a, a)], 1)]
    room = cap - (len(D) - 1)
    raw = []
    for u in pool:
        if u < 2:
            continue
        q, r = divmod(v, u)
        if r == 0:
            raw.append((1, [q], [(v, "*", u, q)]))
        elif q == 1:
            raw.append((1, [r], [(v, "+", u, r)]))
        else:
            raw.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
        if r and (q + 1) * u <= limit:
            raw.append((2, [q + 1, u - r], [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, u - r)]))
    small = lambda x: _bits(x) <= theta  # noqa: E731
    if score in ("phi", "tie"):
        ph = lambda x: max(0, _bits(x) - theta)  # noqa: E731
        out = []
        for cost, new, tr in raw:
            fresh = [x for x in set(new) if x not in ps]
            held = [x for x in fresh if not (jq and small(x))]
            if len(held) > room:
                continue
            extra = sum(1 for x in fresh if small(x))
            den = cost + xw * extra
            out.append(((ph(v) - sum(ph(x) for x in fresh)) / den, new, tr, cost, fresh, den))
        if score == "tie" and out:
            # h only for the candidates tied (within 1e-9) with the best phi score
            top = max(o[0] for o in out)
            tied = [o for o in out if o[0] >= top - 1e-9]
            if len(tied) > 1:
                need = sorted({x for o in tied for x in o[4]} | {v})
                hs = H.batch(need, np.array(pool, dtype=np.int64))
                out = [(o[0] + TIE_EPS * (hs[v] - sum(hs[x] for x in o[4])) / o[5], *o[1:])
                       if o[0] >= top - 1e-9 else o for o in out]
        return [o[:4] for o in out]
    else:
        need = {x for _, new, _ in raw for x in new if x not in ps}
        need.add(v)
        hs = H.batch(sorted(need), np.array(pool, dtype=np.int64))
    out = []
    for cost, new, tr in raw:
        fresh = [x for x in set(new) if x not in ps]
        held = [x for x in fresh if not (jq and small(x))]
        if len(held) > room:
            continue
        extra = sum(1 for x in fresh if small(x))
        if score == "ratio":
            sc = (hs[v] - sum(hs[x] for x in fresh)) / (cost + xw * extra)
        elif score == "add":
            sc = hs[v] - sum(hs[x] for x in fresh) - cost - xw * extra
        elif score == "hclip":     # φ with bits replaced by h: max(0, h - tau)
            tau = H.tau(theta)
            hc = lambda x: max(0, hs[x] - tau)  # noqa: E731
            sc = (hc(v) - sum(hc(x) for x in fresh)) / (cost + xw * extra)
        else:
            raise ValueError(score)
        out.append((sc, new, tr, cost))
    return out


def _cands_share(v, D, starts, limit, cap, theta, H, xw, beta=1.0, kg=8, M=8, helpers=True, gcache=None,
                 form="phi"):
    """Shared-replacement scoring (coordinator's extra task).

    Base: the φ score of `_cands`. Helper candidates x that are NOT demands are added
    as radices: x in {a - b, a // b, a // b + 1} for the 8 largest pool values a > b,
    each priced h(x | pool) (1 for a difference of two demands). The top-M candidates
    by the preliminary score get  + beta * Σ_{fresh x} gain(x) / den, with
    gain(x) = Σ_{d in kg largest other demands} max(0, h(d | A) - h(d | A + x)).
    form="add": the literal ranking  -(cost + Σ h(fresh) - h(v)) + beta * Σ gain  instead."""
    base = _cands(v, D, starts, limit, cap, theta, H, xw, "phi")
    if base and base[0][0] >= 1e9:
        return base
    pool = sorted(u for u in (D | starts) if u < v)
    ps = set(pool)
    pool_arr = np.array(pool, dtype=np.int64)
    room = cap - (len(D) - 1)
    ph = lambda x: max(0, _bits(x) - theta)  # noqa: E731
    small = lambda x: _bits(x) <= theta  # noqa: E731
    cands = []      # (prelim, new, tr, cost, fresh, den)
    for sc, new, tr, cost in base:
        fresh = [x for x in set(new) if x not in ps]
        den = cost + xw * sum(1 for x in fresh if small(x))
        cands.append((sc, new, tr, cost, fresh, den))
    if helpers:
        big = pool[-8:]
        xs = set()
        for i, a in enumerate(big):
            for b in big[:i]:
                if b < 2:
                    continue
                for x in (a - b, a // b, a // b + 1):
                    if 2 <= x < v and x not in ps and not small(x):
                        xs.add(x)
        if xs:
            hx = H.batch(sorted(xs), pool_arr)
            for x in xs:
                q, r = divmod(v, x)
                raw = []
                if r == 0:
                    raw.append((1, [x, q], [(v, "*", x, q)]))
                elif q == 1:
                    raw.append((1, [x, r], [(v, "+", x, r)]))
                else:
                    raw.append((2, [x, q, r], [(q * x, "*", x, q), (v, "+", q * x, r)]))
                if r and (q + 1) * x <= limit:
                    raw.append((2, [x, q + 1, x - r], [((q + 1) * x, "*", x, q + 1), (v, "-", (q + 1) * x, x - r)]))
                for cost, new, tr in raw:
                    fresh = [y for y in set(new) if y not in ps]
                    if len(fresh) > room:
                        continue
                    extra = sum(1 for y in fresh if small(y))
                    den = cost + hx[x] + xw * extra
                    sc = (ph(v) - sum(ph(y) for y in fresh if y != x)) / den
                    cands.append((sc, new, tr, cost + hx[x], fresh, den))
    if form == "add" and cands:
        need = sorted({x for c in cands for x in c[4]} | {v})
        hs = H.batch(need, pool_arr)
        # cost already includes h(x) for a non-demand helper x; do not count it twice
        cands = [(-(c[3] + sum(hs[x] for x in c[4] if not (len(c[1]) == 3 and x == c[1][0])) - hs[v]),
                  c[1], c[2], c[3], c[4], 1.0) for c in cands]
    if beta > 0 and cands:
        cands.sort(key=lambda c: -c[0])
        others = sorted(d for d in D if d != v and not small(d))[-kg:]
        if others:
            ds = np.array(others, dtype=np.int64)
            av = np.array(sorted((D | starts) - {v}), dtype=np.int64)
            hb = H.o.base_excl(ds, av)
            if gcache is None:
                gcache = {}
            out = []
            for i, c in enumerate(cands):
                if i < M:
                    g = 0
                    for x in c[4]:
                        if small(x):
                            continue
                        if x not in gcache:
                            gcache[x] = H.o.gain(x, ds, hb, av)
                        g += gcache[x]
                    c = (c[0] + beta * g / c[5],) + c[1:]
                out.append(c)
            cands = out
    return [c[:4] for c in cands]


def backward(p, theta, cap, xw=1.0, look=1, score="ratio", H=None, jq=0, share=None):
    """Greedy backward demand search (copy of bd_mitm.backward with h scoring)."""
    if H is None and score != "phi":
        H = _H(p)
    starts = set(p.starting_values)
    limit = p.value_limit
    D = set(p.targets) - starts
    steps = []
    maxD = len(D)
    while True:
        big = sorted((d for d in D if _bits(d) > theta), reverse=True)
        if not big:
            break
        best, v = None, None
        for w in big[:look]:
            if score == "share":
                cs = _cands_share(w, D, starts, limit, cap, theta, H, xw, **(share or {}))
            else:
                cs = _cands(w, D, starts, limit, cap, theta, H, xw, score, jq)
            r = max(cs, key=lambda c: c[0]) if cs else None
            if r is not None and (best is None or r[0] > best[0]):
                best, v = r, w
            if best is not None and best[0] >= 1e9:
                break
        if best is None:
            v = big[0]
            best = (0, [], [(v, "PLAN", 0, 0)], 0)
        D.discard(v)
        for x in best[1]:
            if x not in starts and not (jq and _bits(x) <= theta and x not in D):
                D.add(x)
        maxD = max(maxD, len(D))
        steps.append(best[2])
    fwd = []
    for tr in reversed(steps):
        fwd.extend(tr)
    return D, fwd, maxD


def beam_backward(p, theta, cap, xw=0.5, width=5, branch=3, w=1.0, score="tie",
                  H=None, look=1, top=3, ctg="h", share=None):
    """Beam over demand sets, f = g + w·H(D). Returns up to `top` (f, D, fwd) terminals.

    Children of a state: the `branch` best-scored reductions (`score`) of each of the
    `look` largest demands. ctg="h": H(D) = Σ h(d | starts + smaller demands);
    ctg="bits": the same per-puzzle line kappa*bits + c0 without the oracle (control)."""
    if H is None:
        H = _H(p)
    starts = set(p.starting_values)
    limit = p.value_limit
    D0 = frozenset(set(p.targets) - starts)
    beam = [(0.0, 0, D0, ())]
    terminals = []
    hcache = {}
    dcache = {}

    def Hset(D):
        k = D
        if k not in hcache:
            if ctg == "h":
                hcache[k] = set_cost(H, D, starts, dcache)
            else:
                hcache[k] = sum(H.o.kappa * _bits(d) + H.o.c0 for d in D if d not in starts)
        return hcache[k]

    it = 0
    while beam and it < 10000:
        it += 1
        nxt = {}
        for f, g, D, steps in beam:
            big = sorted((d for d in D if _bits(d) > theta), reverse=True)
            if not big:
                terminals.append((f, g, D, steps))
                continue
            Ds = set(D)
            opts = []
            for v in big[:look]:
                if score == "share":
                    cs = _cands_share(v, Ds, starts, limit, cap, theta, H, xw, **(share or {}))
                else:
                    cs = _cands(v, Ds, starts, limit, cap, theta, H, xw, score)
                cs.sort(key=lambda c: -c[0])
                for c in cs[:branch]:
                    opts.append((v, c))
                if cs and cs[0][0] >= 1e9:
                    break
            if not opts:
                v = big[0]
                opts = [(v, (0, [], [(v, "PLAN", 0, 0)], 6))]
            for v, (sc, new, tr, cost) in opts:
                D2 = set(Ds)
                D2.discard(v)
                for x in new:
                    if x not in starts:
                        D2.add(x)
                D2 = frozenset(D2)
                if len(D2) > cap + 1:
                    continue
                g2 = g + cost
                f2 = g2 + w * Hset(D2)
                if D2 not in nxt or nxt[D2][0] > f2:
                    nxt[D2] = (f2, g2, D2, steps + (tr,))
        beam = sorted(nxt.values(), key=lambda s: s[0])[:width]
    terminals.sort(key=lambda s: s[0])
    out = []
    for f, g, D, steps in terminals[:top]:
        fwd = []
        for tr in reversed(steps):
            fwd.extend(tr)
        out.append((f, set(D), fwd))
    return out


def run_beam(p, H, b, top=3):
    """Beam setting b = (theta, cap, xw, width, branch, w, score, ctg): shortest completed
    program of the `top` best terminals; if none completes (register overflow at a
    high cap), retry with cap - 2 down to 38. Returns None if nothing works."""
    th, cap, xw, width, branch, w, sc, ctg = b
    while True:
        best = None
        try:
            res = beam_backward(p, th, cap, xw, width, branch, w, sc, H, ctg=ctg, top=top)
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            res = []
        for _, D, f in res:
            try:
                prog = complete(p, D, f)
            except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
                continue
            if best is None or len(prog) < len(best):
                best = prog
        if best is not None or cap <= 38:
            return best
        cap -= 2


# greedy h-scored configurations (theta, cap, xw, look, score); not used by default (worse than φ)
H_CONFIGS = [(4, 40, 0.25, 5, "tie"), (6, 40, 0.5, 2, "tie")]
# beam settings (theta, cap, xw, width, branch, w, expansion score, cost-to-go), fixed on practice[2::4]
H_BEAMS = [(4, 40, 0.25, 10, 3, 0.5, "phi", "h"), (4, 44, 0.5, 5, 3, 0.5, "phi", "h")]
BITS_BEAMS = [(4, 40, 0.25, 10, 3, 0.5, "phi", "bits"), (4, 44, 0.5, 5, 3, 0.5, "phi", "bits")]
SHARE = [(4, 40, 0.25, 5, {"beta": 1.0, "helpers": True})]


def solve(puzzle: Puzzle, beams=None, greedy=(), share=(), c13: bool = True,
          time_limit: float = 15.0, stats: dict | None = None) -> Program:
    """Shortest verified program of: bd_search (`bd_mitm` with SEARCH_CONFIGS, if c13),
    the backward beams `beams` (default H_BEAMS + BITS_BEAMS), greedy h-scored configs
    `greedy` and shared-replacement greedy configs `share`. Beams run cheapest first
    (bits before h); no new beam/greedy run starts after `time_limit` seconds."""
    t0 = time.perf_counter()
    if stats is None:
        stats = {}
    if beams is None:
        beams = BITS_BEAMS + H_BEAMS
    deadline = t0 + time_limit
    cands = []
    if c13:
        try:
            cands.append(("c13", bd_mitm.solve(puzzle, configs=bd_mitm.SEARCH_CONFIGS, time_limit=60.0)))
        except RuntimeError:
            pass
    H = _H(puzzle)
    for b in beams:
        if cands and time.perf_counter() > deadline:
            break
        prog = run_beam(puzzle, H, b)
        if prog is not None:
            cands.append((("beam",) + tuple(b), prog))
    for th, cap, xw, lk, sc in greedy:
        if cands and time.perf_counter() > deadline:
            break
        try:
            D, fwd, _ = backward(puzzle, th, cap, xw, lk, sc, H)
            cands.append((("g", th, cap, xw, lk, sc), complete(puzzle, D, fwd)))
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            pass
    for th, cap, xw, lk, sp in share:
        if cands and time.perf_counter() > deadline:
            break
        try:
            D, fwd, _ = backward(puzzle, th, cap, xw, lk, "share", H, share=sp)
            cands.append((("share", th, cap, xw, lk), complete(puzzle, D, fwd)))
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            pass
    if not cands:
        raise RuntimeError(f"{puzzle.id}: no bd_dist configuration succeeded")
    cfg, best = min(cands, key=lambda c: len(c[1]))
    check_program(puzzle, best)
    stats["cfg"] = cfg
    stats["time"] = time.perf_counter() - t0
    return best


__all__ = ["backward", "beam_backward", "run_beam", "solve", "set_cost", "H_BEAMS", "BITS_BEAMS", "SHARE"]
