"""split_beam with one-step look-ahead across targets (report/split_beam_lookahead.md).

Same constructor as split_beam.construct (pool, E1/E2, residual beam, cheapest-first), but when choosing what to
materialise next it compares a few candidate plans:

  * candidates: the `ntgt` cheapest targets (narrow price), each with up to `nalt` distinct width-8 plans whose
    cost is within `slack` of that target's best plan;
  * each candidate is materialised on a shadow copy of the defs; its new values N go into an *overlay* of the
    current M (N at cost 0, N o V and N o N at cost 1; no E2 delta, no rebuild);
  * the remaining targets (all, or the `sample` cheapest plus every candidate target) are re-priced against the
    overlay with the same narrow beam as the round pricing;
  * score = own cost + lam * sum(estimated cost of the other remaining targets); lowest score is materialised.

lookahead = lam = 0 is exactly split_beam.construct (cheapest-first).
"""
from __future__ import annotations

import copy

import numpy as np

from .io import Program, Puzzle
from .split_beam import Pool, materialise, plan_target
from .verify import check_program
from .virtual_registers import squeeze


def plan_alts(pool: Pool, t: int, width: int = 8, depth: int = 10, beta: float = 7.0, nsum: int = 2,
              nprod: int = 6, slack: int = 1, nalt: int = 2):
    """Like plan_target (lvl 0) but keeps every completed plan within `slack` of the best; returns sorted list."""
    import math
    from .split_beam import expand, split_options
    if pool.cost(t) == 0:
        return [(0, [])]
    beam = [(0.0, 0, t, ())]
    done = []
    best = 10 ** 9
    mingain, maxlvl = 2.0, 5
    for _ in range(depth):
        nxt = {}
        for _, c, r, steps in beam:
            ch = expand(pool, r, nsum, nprod, beta)
            if maxlvl > 0 and r > 1 << 12:
                gain = max((r.bit_length() - rr.bit_length()) / max(dc, 1) for dc, rr, _ in ch)
                if r == t and gain < 3 or gain < mingain:
                    ch += split_options(pool, r, 0, beta=beta)
            for dc, rr, st in ch:
                cc = c + dc
                if cc > best + slack:
                    continue
                s2 = steps + ((r, rr, st),)
                if rr == 0:
                    done.append((cc, s2))
                    best = min(best, cc)
                    continue
                if rr >= r or (r > 1 << 16 and st[0] != "q" and r.bit_length() - rr.bit_length() < mingain * dc):
                    continue
                sc = cc + math.log2(rr + 1) / beta
                if rr not in nxt or nxt[rr][0] > sc:
                    nxt[rr] = (sc, cc, rr, s2)
        if not nxt:
            break
        beam = sorted(nxt.values())[:width]
        if beam[0][0] > best + slack:
            break
    done = [d for d in done if d[0] <= best + slack]
    done.sort(key=lambda d: d[0])
    return done


class Overlay:
    """Read-only view of a pool's M/A arrays plus a candidate's new values (for pricing only, never materialised)."""

    def __init__(self, pool: Pool, N: list):
        self.L, self.ctg, self.memo = pool.L, None, {}
        self.zero = set(pool.V) | set(pool.defs) | set(N)
        L = pool.L
        Nv = np.array(sorted(set(N) - set(pool.V)), dtype=np.int64)
        Va = np.array(sorted(set(pool.V) | set(N)), dtype=np.int64)
        one = []
        for n in Nv:
            n = np.int64(n)
            one += [Va + n, np.abs(Va - n)]
            one.append(Va[Va <= L // n] * n)
            one.append(Va[(Va % n) == 0] // n)
            one.append(n // Va[(n % Va) == 0])
        one = np.concatenate(one) if one else np.zeros(0, np.int64)
        one = np.unique(one[(one > 0) & (one <= L)])
        Mv, Mc = pool.Mv, pool.Mc.copy()
        Av, Ac = pool.Av, pool.Ac.copy()
        for X, c in ((Nv, 0), (one, 1)):
            Mv, Mc = self._merge(Mv, Mc, X, c)
            Av, Ac = self._merge(Av, Ac, X, c, sorted_=False)
        self.Mv, self.Mc, self.Mf = Mv, Mc, Mv.astype(np.float64)
        self.Av, self.Ac, self.Af = Av, Ac, Av.astype(np.float64)

    @staticmethod
    def _merge(Mv, Mc, X, c, sorted_=True):
        if len(X) == 0:
            return Mv, Mc
        if not sorted_:                       # A = V u E1 is not one sorted array: just lower costs / append
            o = np.argsort(Mv, kind="stable")
            s = Mv[o]
            i = np.clip(np.searchsorted(s, X), 0, len(s) - 1)
            hit = s[i] == X
            Mc[o[i[hit]]] = np.minimum(Mc[o[i[hit]]], c)
            add = X[~hit]
            return np.concatenate([Mv, add]), np.concatenate([Mc, np.full(len(add), c, np.int8)])
        i = np.searchsorted(Mv, X)
        ic = np.clip(i, 0, len(Mv) - 1)
        hit = Mv[ic] == X
        Mc[ic[hit]] = np.minimum(Mc[ic[hit]], c)
        add = ~hit
        return np.insert(Mv, i[add], X[add]), np.insert(Mc, i[add], np.int8(c))

    def cost(self, v: int) -> int:
        if v in self.zero:
            return 0
        i = int(np.searchsorted(self.Mv, v))
        if i < len(self.Mv) and int(self.Mv[i]) == v:
            return int(self.Mc[i])
        return 99


def construct_la(puzzle: Puzzle, K: int = 128, width: int = 8, pwidth: int = 2, depth: int = 10,
                 beta: float = 7.0, lam: float = 0.4, ntgt: int = 2, nalt: int = 2, slack: int = 1,
                 sample: int = 0, stats: dict | None = None):
    pool = Pool(puzzle, K)
    rem = set(puzzle.targets) - pool.starts
    nla = 0
    while rem:
        if pool.dirty:
            pool.build()
        prices = []
        for t in sorted(rem):
            c, steps = plan_target(pool, t, width=pwidth, depth=depth, beta=beta, nprod=3)
            prices.append((c, t, steps))
        prices.sort(key=lambda x: (x[0], x[1]))
        c, t, steps = prices[0]
        if c > 1 and width > pwidth:
            c2, s2 = plan_target(pool, t, width=width, depth=depth, beta=beta)
            if s2 is not None and c2 < c:
                c, steps = c2, s2
        if steps is None:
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
        if lam > 0 and c > 1 and len(rem) > 1:
            # ---- one-step look-ahead over a few candidate plans
            cands = []
            for cp, tt, sp in prices[:ntgt]:
                if sp is None:
                    continue
                alts = plan_alts(pool, tt, width=width, depth=depth, beta=beta, slack=slack, nalt=nalt)
                if sp and not any(a[0] <= cp for a in alts):
                    alts.append((cp, sp))
                seen = set()
                for ca, sa in sorted(alts, key=lambda a: a[0]):
                    sh = copy.copy(pool)
                    sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
                    N = materialise(sh, sa)
                    key = frozenset(N)
                    if key in seen:
                        continue
                    seen.add(key)
                    cands.append((ca, tt, sa, N))
                    if len(seen) >= nalt:
                        break
            if len(cands) > 1:
                ctg_set = {x[1] for x in cands}
                others = [x for x in prices if x[2] is not None]
                if sample and len(others) > sample:
                    R = [x[1] for x in others[:sample]]
                    R += [tt for tt in ctg_set if tt not in R]
                else:
                    R = [x[1] for x in others]
                sh = copy.copy(pool)
                sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
                key0 = (t, frozenset(materialise(sh, steps)))
                best = None
                for ca, tt, sa, N in cands:
                    ov = Overlay(pool, N)
                    Ns = set(N)
                    est = 0.0
                    for u in R:
                        if u == tt or u in Ns:
                            continue
                        cu, su = plan_target(ov, u, width=pwidth, depth=depth, beta=beta, nprod=3)
                        est += cu if su is not None else 2 * prices_d(prices, u)
                    sc = ca + lam * est
                    if best is None or sc < best[0]:
                        best = (sc, ca, tt, sa, (tt, frozenset(N)))
                if best[4] != key0:
                    nla += 1
                _, c, t, steps, _ = best
        new = materialise(pool, steps)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
    if stats is not None:
        stats["la_changed"] = stats.get("la_changed", 0) + nla
    return pool


def prices_d(prices, u):
    for c, t, _ in prices:
        if t == u:
            return c
    return 0


def solve_la(puzzle: Puzzle, K=(128, 96), lam: float = 0.4, stats: dict | None = None, **kw) -> Program:
    Ks = (K,) if isinstance(K, int) else K
    best = None
    for k in Ks:
        pool = construct_la(puzzle, k, lam=lam, stats=stats, **kw)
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
            break
    if best is None:
        raise RuntimeError(f"{puzzle.id}: squeeze failed")
    return best


def detlns_la(puzzle: Puzzle, lns_time: float = 30.0, seed: int = 0, **kw) -> Program:
    from .value_lns import improve
    prog = solve_la(puzzle, **kw)
    if lns_time > 0:
        prog = improve(puzzle, [prog], time_limit=lns_time, seed=seed)
    check_program(puzzle, prog)
    return prog
