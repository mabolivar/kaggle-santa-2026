"""pilot3 G2 (issue #7): two deterministic construction ideas on top of `rank_generate` (opt-in research code).

Frozen ideas (docs/plans/pilot3_generators-results.md, "Frozen protocol"):

  A  partner window   (PROPOSAL change, scoring unchanged).  Before the 3-goal window is formed, pick for the
                      committed goal t the remaining target u* with a cheap target difference d = |t-u|
                      (pool cost(d) <= 2, minimal (cost(d), price(u), u)), and replace the LAST base window goal by
                      u*.  Plan lists are the unchanged base lists (nalt 8, anchor slot 0).  Exact union scoring.
  S  lookahead price  (SCORING change, proposal lists identical to the old `chain` family: base + <=3 chain extras).
                      Candidate first actions = distinct (by value set) of {control action C, window-exact optimum
                      over the extended lists P, best chain extra F}.  Each candidate X is committed, ONE additional
                      control replanning step X2 is taken, and X is priced by  len(defs) + sum of the remaining
                      single-target prices at the next decision (pwidth plans).  Lowest price wins, ties -> C.

Reference arm P = extended lists + window-cost scoring (the pilot-wave `chain` arm), used for the one-factor split.
"""
from __future__ import annotations

import copy
import time

from . import pulse_sbalt as PS
from . import rank_generate as G
from . import rank_manifest as rm
from .split_beam import plan_target

EXT_FAMS = ("chain",)
NODE_CAP = 200_000
STATS: dict = {}


def reset_stats() -> None:
    STATS.clear()
    for k in ("legal_checked", "legal_violations", "lookahead_calls", "cpu_lookahead", "cpu_gen"):
        STATS[k] = 0.0 if k.startswith("cpu") else 0


reset_stats()


def vset(defs) -> frozenset:
    return frozenset(d[0] for d in defs)


# ------------------------------------------------------------------------------------------------ witnesses
def legal_witness(pool, defs) -> bool:
    """Every definition is a positive integer <= value limit, built from operands that are starts, pool values or
    EARLIER definitions of the same action (so no import from another plan, no cycle), exact division."""
    have = set(pool.starts) | set(pool.defs)
    seen = set()
    ok = True
    for r, op, a, b in defs:
        if not (isinstance(r, int) and 0 < r <= pool.L and a in have and b in have and r not in seen):
            ok = False
            break
        if G._apply(op, a, b) != r:
            ok = False
            break
        seen.add(r)
        have.add(r)
    STATS["legal_checked"] += 1
    STATS["legal_violations"] += (not ok)
    return ok


# ------------------------------------------------------------------------------------------------ idea A
def pick_partner(pool, t: int, rem, prices: dict, exclude) -> tuple:
    """(u*, d, cost(d)) or None.  prices: u -> (c, steps).  Relation = cheap target difference."""
    best = None
    for u in sorted(rem):
        if u == t or u in exclude or prices.get(u, (None, None))[1] is None:
            continue
        d = abs(t - u)
        if d == 0:
            continue
        cd = pool.cost(d)
        if cd > 2:                                   # reachable from the frozen pool with <= 2 writes (as chain)
            continue
        key = (cd, prices[u][0], u)
        if best is None or key < best[0]:
            best = (key, u, d, cd)
    return None if best is None else best[1:]


def arm_A(puzzle, dec, base: dict):
    """Partner window.  `base` is G.decide's output for the control (lists, order, defs, info)."""
    pool, t = dec.pool, dec.t
    meta = {"eligible": False, "partner": None, "window_changed": False}
    order, lists = base["order"], base["lists"]
    if base["n_plans"] <= 1:
        return base["defs"], meta
    prices = {u: (c, s) for c, u, s in dec.prices}
    pr = pick_partner(pool, t, dec.rem, prices, set(order))
    if pr is None:
        return base["defs"], meta
    u, d, cd = pr
    meta.update(eligible=True, partner=u, d_cost=cd)
    P = dec.params
    targets = frozenset(puzzle.targets)
    cu, su = prices[u]
    if cu > 1 and P["width"] > P["pwidth"]:
        c2, s2 = plan_target(pool, u, width=P["width"], depth=P["depth"], beta=P["beta"])
        if s2 is not None and c2 < cu:
            su = s2
    lu = PS.alternatives(pool, u, su, P["nalt"], targets, P["awidth"], P["depth"], P["beta"], P["slack"])
    if not (lu[0][1] and lu[0][1][-1][0] == u):
        return base["defs"], meta
    new_order = list(order[:2]) + [u] if len(order) >= 3 else list(order) + [u]
    new_lists = {g: lists[g] for g in new_order if g in lists}
    new_lists[u] = lu
    meta["window_changed"] = True
    opt, info = PS.select_window(PS.fixture_for(pool, puzzle, new_lists), new_order, "exact", NODE_CAP)
    anchor_src = sum(len(new_lists[g]) for g in sorted(new_lists) if g < t)
    meta.update(slot=opt.src - anchor_src, chosen=info["chosen"], nodes=info["nodes"], status=info["status"])
    return [list(x) for x in opt.steps], meta


# ------------------------------------------------------------------------------------------------ idea P / S
def ext_lists(puzzle, dec, tagw: dict):
    alt = lambda *a: G.alternatives_ext(*a, families=EXT_FAMS, info=tagw)       # noqa: E731
    return G.window_lists(puzzle, dec.pool, dec, alt)


def arm_P(puzzle, dec, base: dict, tagw: dict):
    """Extended lists, exact window cost.  Returns (defs, meta, F) with F = best chain extra of t (or None)."""
    t0 = time.process_time()
    order, lists = ext_lists(puzzle, dec, tagw)
    STATS["cpu_gen"] += time.process_time() - t0
    nb = base["n_plans"]
    extras = {g: len(lists[g]) - len(base["lists"][g]) for g in lists if g in base["lists"]}
    meta = {"extras_t": len(lists[dec.t]) - nb, "extras_window": int(sum(max(0, v) for v in extras.values())),
            "same_window": order == base["order"]}
    if sum(max(0, v) for v in extras.values()) == 0 or len(lists[dec.t]) <= 1:
        return base["defs"], meta, None
    opt, info = PS.select_window(PS.fixture_for(dec.pool, puzzle, lists), order, "exact", NODE_CAP)
    anchor_src = sum(len(lists[g]) for g in sorted(lists) if g < dec.t)
    slot = opt.src - anchor_src
    meta.update(slot=slot, chosen=info["chosen"], family=slot >= nb)
    F = [list(x) for x in lists[dec.t][nb][1]] if len(lists[dec.t]) > nb else None
    return [list(x) for x in opt.steps], meta, F


def lookahead_price(puzzle, dec, defs) -> float:
    """Commit `defs`, take ONE additional control replanning step, then price the state:
    len(defs) + sum of single-target plan prices of the remaining targets at the next decision."""
    t0 = time.process_time()
    calls = [0]

    def h(d):
        calls[0] += 1
        if calls[0] == 1:
            return {"defs": defs}
        return {"defs": G.decide(puzzle, d.pool, d, PS.alternatives)["defs"]}

    pool, rem, d3 = rm.run_loop(puzzle, nalt=dec.params["nalt"], pool=copy.deepcopy(dec.pool), rem=set(dec.rem),
                                start_index=dec.index, hook=h, stop_at=dec.index + 2)
    price = len(pool.defs) + (0 if d3 is None else sum(c for c, _, _ in d3.prices))
    STATS["lookahead_calls"] += 1
    STATS["cpu_lookahead"] += time.process_time() - t0
    return price


def arm_S(puzzle, dec, base: dict, P_defs, F_defs):
    """Lookahead scoring among the distinct executable candidates {C, P, F}."""
    cands = [("C", base["defs"])]
    for name, d in (("P", P_defs), ("F", F_defs)):
        if d is not None and all(vset(d) != vset(x) for _, x in cands):
            cands.append((name, d))
    meta = {"n_cands": len(cands), "names": [n for n, _ in cands]}
    if len(cands) == 1:
        return base["defs"], meta
    scored = [(lookahead_price(puzzle, dec, d), i, n, d) for i, (n, d) in enumerate(cands)]
    scored.sort(key=lambda x: (x[0], x[1]))
    meta["scores"] = {n: s for s, _, n, _ in scored}
    meta["chosen"] = scored[0][2]
    return scored[0][3], meta


# ------------------------------------------------------------------------------------------------ one state
def evaluate_state(puzzle, dec, arms=("A", "P", "S")):
    """Control action and each requested arm's action at one decision.  Returns (acts, meta, cpu)."""
    cpu = {}
    t0 = time.process_time()
    base = G.decide(puzzle, dec.pool, dec, PS.alternatives)
    cpu["C"] = time.process_time() - t0
    acts = {"C": base["defs"]}
    meta = {"C_anchor": base["anchor"], "C_slot": base["slot"], "n_plans": base["n_plans"],
            "C_cost": base["info"] and base["info"]["chosen"]}
    P_defs = F_defs = None
    if "P" in arms or "S" in arms:
        t0 = time.process_time()
        P_defs, mp, F_defs = arm_P(puzzle, dec, base, {})
        cpu["P"] = time.process_time() - t0
        acts["P"], meta["P"] = P_defs, mp
    if "A" in arms:
        t0 = time.process_time()
        acts["A"], meta["A"] = arm_A(puzzle, dec, base)
        cpu["A"] = time.process_time() - t0
    if "S" in arms:
        t0 = time.process_time()
        acts["S"], meta["S"] = arm_S(puzzle, dec, base, P_defs, F_defs)
        cpu["S"] = time.process_time() - t0
    for a, d in acts.items():
        legal_witness(dec.pool, d)
    return acts, meta, cpu, base


def forced_action(dec, defs, base):
    """Hook return value.  Keeping the anchor returns {"steps": ...} so run_loop does not re-solve the window."""
    if base["anchor"] and defs == base["defs"]:
        return {"steps": dec.steps}
    return {"defs": defs}


def rate(num, den) -> float:
    """Safe rate (zero-coverage case: no eligible states -> 0.0, never a division error)."""
    return 0.0 if not den else num / den
