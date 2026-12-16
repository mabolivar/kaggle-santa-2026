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

`solve(puzzle, ...)` returns the shortest verified program over the greedy
configurations and (optionally) the beam.
"""
from __future__ import annotations

import time

import numpy as np

from . import bd_mitm
from .bd_mitm import complete, promise
from .distance_oracle import DistanceOracle
from .io import Program, Puzzle


def _bits(x):
    return x.bit_length()


class _H:
    """h(x | starts + pool) with the pool given per call (batched)."""

    def __init__(self, p):
        self.o = DistanceOracle(p.starting_values, p.value_limit)
        self.starts = set(p.starting_values)

    def batch(self, xs, pool_arr):
        if not xs:
            return {}
        c, _ = self.o.many(xs, av_arr=pool_arr)
        return dict(zip(xs, c.tolist()))



def set_cost(H, D, starts):
    """Σ_d h(d | starts + demands < d): radices that are demands are paid once."""
    arr = np.array(sorted(set(starts).union(D)), dtype=np.int64)
    ds = np.array(sorted(set(D) - set(starts)), dtype=np.int64)
    return int(H.o.set_cost_sorted(ds, arr))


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
    if score == "phi":
        hv = None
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
        if score == "phi":
            ph = lambda x: max(0, _bits(x) - theta)  # noqa: E731
            sc = (ph(v) - sum(ph(x) for x in fresh)) / (cost + xw * extra)
        elif score == "ratio":
            sc = (hs[v] - sum(hs[x] for x in fresh)) / (cost + xw * extra)
        else:  # add
            sc = hs[v] - sum(hs[x] for x in fresh) - cost - xw * extra
        out.append((sc, new, tr, cost))
    return out


def backward(p, theta, cap, xw=1.0, look=1, score="ratio", H=None, jq=0):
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


def beam_backward(p, theta, cap, xw=0.5, width=5, branch=3, w=1.0, score="ratio",
                  H=None, look=1, top=3, max_states=200000):
    """Beam over demand sets, f = g + w·H(D). Returns up to `top` (f, D, fwd) terminals."""
    if H is None:
        H = _H(p)
    starts = set(p.starting_values)
    limit = p.value_limit
    D0 = frozenset(set(p.targets) - starts)
    beam = [(0.0, 0, D0, ())]
    terminals = []
    hcache = {}

    def Hset(D):
        k = D
        if k not in hcache:
            hcache[k] = set_cost(H, D, starts)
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


# greedy configurations (theta, cap, xw, look, score)
H_CONFIGS = [(4, 40, 0.25, 5, "ratio"), (4, 42, 0.5, 5, "ratio"), (6, 40, 0.5, 2, "ratio"),
             (8, 38, 1.0, 1, "ratio"), (4, 40, 0.5, 5, "add"), (6, 40, 0.5, 2, "add")]


def solve(puzzle: Puzzle, time_limit: float = 60.0, configs=None, beam=None, with_phi: bool = False,
          stats: dict | None = None) -> Program:
    """Shortest verified program over h-scored greedy configs (+ optional beam runs).

    beam: list of (theta, cap, xw, width, branch, w, score) beam settings.
    with_phi: also run bd_mitm.SEARCH_CONFIGS (the original φ ranking)."""
    t0 = time.perf_counter()
    deadline = t0 + time_limit
    if stats is None:
        stats = {}
    H = _H(puzzle)
    jobs = []
    seen = set()
    for cfg in (H_CONFIGS if configs is None else configs):
        th, cap, xw, lk, sc = cfg
        try:
            D, fwd, _ = backward(puzzle, th, cap, xw, lk, sc, H)
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            continue
        key = (frozenset(D), tuple(fwd))
        if key not in seen:
            seen.add(key)
            jobs.append((("g",) + tuple(cfg), D, fwd))
    if with_phi:
        for cfg in bd_mitm.SEARCH_CONFIGS:
            th, cap, jq, xw, lk = cfg
            try:
                D, fwd, _ = bd_mitm.backward(puzzle, th, cap, jq, xw, lk)
            except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
                continue
            key = (frozenset(D), tuple(fwd))
            if key not in seen:
                seen.add(key)
                jobs.append((("phi",) + tuple(cfg), D, fwd))
    for bcfg in (beam or []):
        th, cap, xw, width, branch, w, sc = bcfg
        if time.perf_counter() > deadline:
            break
        try:
            res = beam_backward(puzzle, th, cap, xw, width, branch, w, sc, H)
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            continue
        for _, D, fwd in res:
            key = (frozenset(D), tuple(fwd))
            if key not in seen:
                seen.add(key)
                jobs.append((("b",) + tuple(bcfg), D, fwd))
    best = None
    for cfg, D, fwd in jobs:
        if best is not None and time.perf_counter() > deadline:
            break
        try:
            prog = complete(puzzle, D, fwd)
        except (AssertionError, RuntimeError, KeyError, ValueError, RecursionError):
            continue
        if best is None or len(prog) < len(best):
            best = prog
            stats["cfg"] = cfg
    if best is None:
        raise RuntimeError(f"{puzzle.id}: no bd_dist configuration succeeded")
    stats["time"] = time.perf_counter() - t0
    stats["promise"] = None
    return best


__all__ = ["backward", "beam_backward", "solve", "set_cost", "promise", "H_CONFIGS"]
