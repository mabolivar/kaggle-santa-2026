"""R3: exact window / plan teacher (opt-in research code; no core solver file is changed).

At a sampled decision state build exactly the window U7 would (first target t plus its next two targets by
price, nalt=8 alternatives per target, one frozen pool).  Price each alternative plan of t by PINNING it (all other
plans of t removed BEFORE option pruning) and exactly optimising the remaining lists (prefixes off, node cap
200k, other lists unchanged).  Cost = number of distinct new values written by the union.  The pinned optimum
is certified only for the supplied lists (restricted-exact); a capped search is an upper bound ("bounded").

The module only offers pure helpers (``window_for``, ``pinned_solve``, ``fork_lengths``); the driver is
``scripts/rank_plans.py``.
"""
from __future__ import annotations

import copy
import time

from . import rank_manifest as rm
from .pulse_sbalt import alternatives, fixture_for, program_of
from .pulse_types import Limits
from .pulse_union import (FEASIBLE, OPTIMUM, build_options, exact_select, greedy_select, load_fixture,
                          replay_union, union_witness)
from .split_beam import plan_target

NODE_CAP = 200_000


def window_for(puzzle, pool, dec) -> tuple[list, dict, dict]:
    """Mirror of run_loop's window construction at a decision (nalt from dec.params).
    Returns (order, lists, fixture_obj); lists[g] = [(steps_for_materialise, new_steps)], slot 0 = anchor."""
    P = dec.params
    t, steps, prices = dec.t, dec.steps, dec.prices
    targets = frozenset(puzzle.targets)
    width, pwidth, depth, beta, awidth, slack = (P["width"], P["pwidth"], P["depth"], P["beta"], P["awidth"],
                                                 P["slack"])
    nalt, window = P["nalt"], P["window"]
    order = [t]
    lists = {t: alternatives(pool, t, steps, nalt, targets, awidth, depth, beta, slack)}
    if window > 1:
        for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
            if len(order) >= window:
                break
            if u == t or su is None:
                continue
            if cu > 1 and width > pwidth:
                c2, s2 = plan_target(pool, u, width=width, depth=depth, beta=beta)
                if s2 is not None and c2 < cu:
                    su = s2
            lu = alternatives(pool, u, su, nalt, targets, awidth, depth, beta, slack)
            if lu[0][1] and lu[0][1][-1][0] == u:
                order.append(u)
                lists[u] = lu
    return order, lists, fixture_for(pool, puzzle, lists)


def plan_index(lists: dict, t: int, i: int) -> int:
    """Index of the i-th alternative of goal t among fixture plans (fixture_for lists goals sorted)."""
    return sum(len(lists[g]) for g in sorted(lists) if g < t) + i


def pin_fixture(fx_obj: dict, t: int, keep_idx: int | None) -> dict:
    """Fixture with every plan of goal t removed except fixture plan `keep_idx` (None = free)."""
    if keep_idx is None:
        return fx_obj
    plans = [p for j, p in enumerate(fx_obj["plans"]) if p["goal"] != t or j == keep_idx]
    out = dict(fx_obj)
    out["plans"] = plans
    return out


def solve_fixture(fx_obj: dict, order: list, node_cap: int = NODE_CAP) -> dict:
    """Exact (node-capped) minimum union over the supplied lists, prefixes off, dominated options pruned.
    Returns cost, status ('optimal'|'bounded'|'unknown'), lb, nodes, cpu_s, witness (replayed), chosen plan
    indices per goal.  Capped results never claim optimality."""
    t0 = time.process_time()
    fx = load_fixture(fx_obj)
    opts = build_options(fx, prefixes=False, prune=True)
    g = greedy_select(opts, order=order)
    if g.cost is None:
        return {"status": "infeasible", "cost": None, "lb": None, "nodes": 0, "cpu_s": time.process_time() - t0,
                "witness": None, "chosen": {}, "greedy": None}
    sel = exact_select(opts, Limits(max_nodes=node_cap), incumbent=g)
    wit = union_witness(fx, sel.choice, order)
    n = replay_union(fx, wit)
    if n != sel.cost:
        raise AssertionError(f"witness writes {n} != cost {sel.cost}")
    if sel.status == OPTIMUM:
        status, lb = "optimal", sel.cost
    else:
        status = "bounded"
        lb = sel.best_lb if sel.best_lb is not None else None
    return {"status": status, "cost": sel.cost, "lb": lb, "nodes": sel.nodes,
            "cpu_s": time.process_time() - t0, "witness": wit,
            "chosen": {gg: o.src for gg, o in sel.choice.items()}, "greedy": g.cost,
            "sel_status": sel.status}


def pinned_solve(fx_obj: dict, order: list, t: int, plan_idx: int | None, node_cap: int = NODE_CAP) -> dict:
    return solve_fixture(pin_fixture(fx_obj, t, plan_idx), order, node_cap)


def defs_of(new_steps) -> list:
    return [(r, op, a, b) for r, op, a, b in new_steps]


def lengths(puzzle, pool) -> dict:
    """Full verified physical and virtual length of a completed pool (program_of re-checks the program)."""
    prog, info = program_of(puzzle, pool)
    return {"physical": None if prog is None else len(prog), "virtual": len(pool.defs),
            "needed": info.get("values"), "exact_fit": info.get("exact_fit")}


def fork_lengths(puzzle, snap, new_steps, **kw) -> tuple[dict, float]:
    """Commit only the first plan (its new definitions) and finish with the continuation (default anchor)."""
    t0 = time.process_time()
    pool = rm.continue_from(puzzle, snap, forced={"defs": defs_of(new_steps)}, **kw)
    out = lengths(puzzle, pool)
    return out, time.process_time() - t0


# ------------------------------------------------------------------------------------ features / online API
FEATURE_NAMES = ["imm_writes", "slot", "helpers_outside_targets", "n_cands", "price_c", "n_remaining",
                 "n_defs", "shared_with_other_window_lists", "targets_written", "imm_minus_min_imm",
                 "anchor_imm_writes", "bitlen_first_target", "window_size"]


def features_of(puzzle, pool, dec, order, lists) -> list:
    """Pre-decision feature vector per candidate of the first target (live state only; no outcomes)."""
    t = dec.t
    tg = set(puzzle.targets)
    cands = lists[t]
    other = set()
    for g in order:
        if g != t:
            other |= {s[0] for _, N in lists[g] for s in N}
    imm = [len(N) for _, N in cands]
    phi = []
    for i, (_, N) in enumerate(cands):
        vals = {s[0] for s in N}
        phi.append([len(N), i, sum(1 for v in vals if v not in tg), len(cands), dec.c, len(dec.rem if hasattr(dec, "rem") else ()),
                    len(pool.defs), len(vals & other), len(vals & tg), len(N) - min(imm), imm[0],
                    t.bit_length(), len(order)])
    return phi


def candidates(dec):
    """Online function: (actions, phi, base).  dec = rank_manifest.Decision (run_loop hook).
    actions: forced dicts {"defs": [...]} (slot order, slot 0 = anchor); base = slot index, so argmin(base) is the
    anchor control.  Window built exactly as U7 would (nalt=8, window=3)."""
    d = copy.copy(dec)
    d.params = dict(dec.params, nalt=8, mode="exact", window=3)
    pool = copy.deepcopy(dec.pool)
    order, lists, _ = window_for(dec.puzzle, pool, d)
    cands = lists[dec.t]
    phi = features_of(dec.puzzle, pool, d, order, lists)
    return [{"defs": defs_of(N)} for _, N in cands], phi, [float(i) for i in range(len(cands))]
