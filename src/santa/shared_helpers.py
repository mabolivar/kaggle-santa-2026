"""U4 shared-helper construction (opt-in screen, Milestone 12).

`construct_shared` is the `split_beam_la.construct_la` loop (cheapest-first target order with one-step
look-ahead over shortlisted single-target plans) plus one opt-in step. On at most `max_shortlists` rounds it
proposes *joint* helpers that no shortlisted single-target plan builds:

  * proposals: for each expensive remaining target t (largest prices, at most `ntop`), balanced splits
    t = x*h +- r with x cheap (pool cost <= 1, about half the bits of t) and r small (pool cost <= 1 or at
    most half the bits of h); h becomes a bundle when it also serves other expensive targets
    u = y*h +- r_u with y cheap and r_u small. Residuals are charged in the costing below.
    A bundle covers 2..4 targets; h itself must cost >= 2 (cheaper values are already priced by the
    beam's products) and must be absent from every shortlisted plan of the round;
  * costing: h is planned from the pool (`plan_target`, full construction cost ch, no cycles since h
    uses only pool values); the top `rollouts` bundles by quick estimate are re-priced over every
    remaining target with h's values available (Overlay), shared definitions counted once and residuals
    included: E_bundle = ch + sum_u price_with_h(u);
  * scheduling: the look-ahead's chosen candidate is re-priced the same way (lambda = 1):
    E_la = c + sum_{u != t} price_with_N(u). A bundle is built when E_bundle <= E_la - margin; the loop then
    continues (h joins the pool, no target is closed this round). Otherwise the round is the LA round.

With max_shortlists = 0 the result is exactly construct_la. Heuristic throughout; nothing is certified.
"""
from __future__ import annotations

import copy
import time

from .io import Program, Puzzle
from .split_beam import Pool, materialise, plan_target
from .split_beam_la import Overlay, plan_alts, prices_d
from .verify import check_program
from .virtual_registers import squeeze


def _cheap(pool, v):
    return v == 0 or pool.cost(v) <= 1


def _small(pool, r, h):
    """Residual worth planning: cheap in the pool, or at most half the bits of the helper."""
    return _cheap(pool, r) or r.bit_length() <= h.bit_length() // 2


def _rcost(pool, r):
    return 0 if r == 0 else (pool.cost(r) if pool.cost(r) <= 2 else 1 + r.bit_length() // 5)


def propose(pool: Pool, prices, shortlisted: set, ntop: int = 8, nx: int = 6, max_targets: int = 4,
            stats: dict | None = None):
    """Joint helper bundles for this round: list of (quick_saving, h, ch, steps_h, targets)."""
    st = stats if stats is not None else {}
    exp = [(c, t) for c, t, s in prices if s is not None and c >= 3]
    exp.sort(key=lambda x: (-x[0], x[1]))
    exp = exp[:ntop]
    if len(exp) < 2:
        return []
    price = {t: c for c, t in exp}
    import numpy as np
    Av = np.array(sorted(int(v) for v, c in zip(pool.Av, pool.Ac) if c <= 1 and v >= 2), dtype=np.int64)
    if len(Av) == 0:
        return []
    cand = {}
    for c, t in exp:
        hb = t.bit_length() / 2
        bits = np.array([int(a).bit_length() for a in Av])
        order = np.argsort(np.abs(bits - hb), kind="stable")[:nx]
        for k in order:
            x = int(Av[k])
            q = t // x
            for h in (q, q + 1):
                if h < 2 or h > pool.L:
                    continue
                r = abs(t - x * h)
                if not _small(pool, r, h):
                    continue
                cand.setdefault(h, set()).add(t)
    st["helpers_seen"] = st.get("helpers_seen", 0) + len(cand)
    out = []
    for h, ts in cand.items():
        if pool.cost(h) <= 1:
            continue
        if h in shortlisted:
            st["helpers_in_shortlist"] = st.get("helpers_in_shortlist", 0) + 1
            continue
        served = set(ts)
        for c, u in exp:
            if u in served:
                continue
            y = (u + h // 2) // h
            if y >= 1 and _cheap(pool, y) and _small(pool, abs(u - y * h), h):
                served.add(u)
        if len(served) < 2:
            continue
        served = set(sorted(served, key=lambda u: -price[u])[:max_targets])
        ch, sh = plan_target(pool, h, width=2, depth=10, nprod=3)
        if sh is None:
            continue
        # quick estimate: each served target becomes about y*h +- r (<= 2 writes beyond h)
        quick = sum(price[u] - 2 - _rcost(pool, abs(u - ((u + h // 2) // h) * h)) for u in served) - ch
        st["bundles"] = st.get("bundles", 0) + 1
        st["bundle_targets_" + str(len(served))] = st.get("bundle_targets_" + str(len(served)), 0) + 1
        if quick > 0:
            out.append((quick, h, ch, sh, tuple(sorted(served))))
    out.sort(key=lambda b: (-b[0], b[1]))
    return out


def construct_shared(puzzle: Puzzle, K: int = 128, width: int = 8, pwidth: int = 2, depth: int = 10,
                     beta: float = 7.0, lam: float = 0.4, ntgt: int = 2, nalt: int = 2, slack: int = 1,
                     max_shortlists: int = 8, rollouts: int = 2, margin: int = 1, stats: dict | None = None,
                     log: list | None = None):
    st = stats if stats is not None else {}
    pool = Pool(puzzle, K)
    rem = set(puzzle.targets) - pool.starts
    shortlists = 0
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
        cands = []
        chosen_est = None
        if lam > 0 and c > 1 and len(rem) > 1:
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
                        best = (sc, ca, tt, sa, (tt, frozenset(N)), est)
                if best[4] != key0:
                    st["la_changed"] = st.get("la_changed", 0) + 1
                _, c, t, steps, _, chosen_est = best
        # ---------------- U4: joint helper proposals on at most `max_shortlists` rounds
        if shortlists < max_shortlists and len(rem) >= 3:
            shortlisted = set()
            for ca, tt, sa, N in cands:
                shortlisted.update(N)
            sh = copy.copy(pool)
            sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
            shortlisted.update(materialise(sh, steps))
            t0 = time.process_time()
            bundles = propose(pool, prices, shortlisted, stats=st)
            if bundles:
                shortlists += 1
                st["shortlists"] = st.get("shortlists", 0) + 1
                R = [x[1] for x in prices if x[2] is not None]
                if chosen_est is None:        # LA did not run: re-price the chosen plan the same way
                    sh = copy.copy(pool)
                    sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
                    N0 = materialise(sh, steps)
                    ov = Overlay(pool, N0)
                    chosen_est = 0.0
                    for u in R:
                        if u == t or u in set(N0):
                            continue
                        cu, su = plan_target(ov, u, width=pwidth, depth=depth, beta=beta, nprod=3)
                        chosen_est += cu if su is not None else 2 * prices_d(prices, u)
                E_la = c + chosen_est
                pick = None
                for quick, h, ch, sh_steps, targets in bundles[:rollouts]:
                    st["rollouts"] = st.get("rollouts", 0) + 1
                    shp = copy.copy(pool)
                    shp.defs, shp.pos = dict(pool.defs), dict(pool.pos)
                    Nh = materialise(shp, sh_steps)
                    ov = Overlay(pool, Nh)
                    Ns = set(Nh)
                    E_b = float(ch)
                    for u in R:
                        if u in Ns:
                            continue
                        cu, su = plan_target(ov, u, width=pwidth, depth=depth, beta=beta, nprod=3)
                        E_b += cu if su is not None else 2 * prices_d(prices, u)
                    rec = dict(h=h, ch=ch, targets=targets, quick=quick, E_bundle=E_b, E_la=E_la,
                               scheduled=False, round_rem=len(rem))
                    if E_b <= E_la - margin and (pick is None or E_b < pick[0]):
                        pick = (E_b, h, sh_steps, rec)
                    if log is not None:
                        log.append(rec)
                st["u4_cpu"] = st.get("u4_cpu", 0.0) + time.process_time() - t0
                if pick is not None:
                    pick[3]["scheduled"] = True
                    st["scheduled"] = st.get("scheduled", 0) + 1
                    new = materialise(pool, pick[2])
                    used = set(new)
                    for v in list(new):
                        d = pool.defs[v]
                        used.update(x for x in (d[1], d[2]) if x in pool.V)
                    pool.touch(used)
                    rem -= set(new)
                    continue
            else:
                st["u4_cpu"] = st.get("u4_cpu", 0.0) + time.process_time() - t0
        new = materialise(pool, steps)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
    return pool


def allocate(puzzle: Puzzle, pool) -> Program | None:
    """Squeeze the virtual DAG into the real registers and verify it (None when squeeze fails)."""
    prog = squeeze(puzzle, pool.defs, pool.pos, {})
    if prog is not None:
        check_program(puzzle, prog)
    return prog
