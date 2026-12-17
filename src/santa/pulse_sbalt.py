"""U7: split_beam alternatives + joint (window) selection. Opt-in research adapter.

split_beam.construct plans one target per round (cheapest narrow price, then a width-8 re-plan) and materialises
that one plan. Here, in the same loop, each round may instead keep up to `nalt` alternative plans per target for a
window of the next `window` targets (split_beam's own price order, against the same pre-commit pool) and choose:

  * mode "greedy": the first window target's plan with the fewest new writes (U2 greedy_select, window order);
  * mode "exact":  plans for all window targets jointly minimising the union of new values (U2 exact_select),

then commit only the first target's chosen plan and advance (rolling horizon: alternatives are regenerated
against the grown pool every round).

Alternative list per target: slot 0 is always split_beam's own plan for that target (for the first target, the
exact plan construct would materialise); the other nalt-1 slots are distinct-value-set plans from
split_beam_la.plan_alts (width `awidth`, cost within `slack` of its best), ordered by fewest new helpers outside
the puzzle's target set, then by writes, then by generation index. nalt=1 reproduces split_beam.construct
exactly (tested). Pool size is `K` as in split_beam (not the alternatives count).

Nothing here changes split_beam*.py or any default path. split_beam, split_beam_la and pulse_union are used as
libraries only.
"""
from __future__ import annotations

import copy
import time

from .io import Program, Puzzle
from .pulse_union import Options, build_options, exact_select, greedy_select, load_fixture
from .pulse_types import Limits
from .split_beam import Pool, construct, materialise, plan_target
from .split_beam_la import plan_alts
from .verify import check_program
from .virtual_registers import squeeze


class CpuCap(Exception):
    pass


def shadow_new(pool: Pool, steps) -> list:
    """New values (creation order) and their defs if `steps` were materialised now. Never touches pool."""
    sh = copy.copy(pool)
    sh.defs, sh.pos = dict(pool.defs), dict(pool.pos)
    new = materialise(sh, steps)
    seen, out = set(), []
    for v in new:
        if v not in seen and v in sh.defs and v not in pool.defs:
            seen.add(v)
            out.append((v,) + tuple(sh.defs[v]))
    return out


def alternatives(pool: Pool, t: int, anchor, nalt: int, targets: frozenset, awidth: int = 8, depth: int = 10,
                 beta: float = 7.0, slack: int = 2) -> list:
    """Up to nalt plans for t: [(steps_for_materialise, new_steps)], slot 0 = anchor (split_beam's own plan)."""
    a_new = shadow_new(pool, anchor)
    out = [(anchor, a_new)]
    if nalt <= 1:
        return out
    seen = {frozenset(s[0] for s in a_new)}
    cand = []
    for i, (c, sa) in enumerate(plan_alts(pool, t, width=awidth, depth=depth, beta=beta, slack=slack)):
        N = shadow_new(pool, sa)
        key = frozenset(s[0] for s in N)
        if not N or key in seen or N[-1][0] != t:
            continue
        seen.add(key)
        helpers = sum(1 for s in N if s[0] not in targets)
        cand.append((helpers, len(N), i, sa, N))
    cand.sort(key=lambda x: (x[0], x[1], x[2]))
    out += [(x[3], x[4]) for x in cand[: nalt - 1]]
    return out


def fixture_for(pool: Pool, puzzle: Puzzle, lists: dict, fid: str = "sbalt") -> dict:
    """Fixture v1 object (pulse_union format) for one window: S = starts u defs, D = window targets."""
    S = sorted(set(pool.starts) | set(pool.defs))
    D = sorted(lists)
    T = sorted(set(puzzle.targets) | set(D))
    plans = []
    for g in D:                                  # list order preserved per goal (slot 0 first)
        for _, N in lists[g]:
            plans.append({"goal": g, "steps": [[r, op, a, b] for r, op, a, b in N]})
    return {"version": 1, "id": fid, "limit": pool.L, "S": S, "D": D, "T": T, "plans": plans}


def select_window(fx_obj: dict, order: list, mode: str, node_cap: int = 200_000):
    """Returns (option for order[0], info). Options are U2 options without incidental prefixes (so that a
    one-plan list always returns its own plan); identical value sets merged, dominated supersets pruned."""
    fx = load_fixture(fx_obj)                     # validates and replays every plan
    opts = build_options(fx, prefixes=False, prune=True)
    g = greedy_select(opts, order=order)
    if mode == "greedy":
        sel = g
    else:
        sel = exact_select(opts, Limits(max_nodes=node_cap), incumbent=g)
    info = {"greedy": g.cost, "chosen": sel.cost, "status": sel.status, "nodes": sel.nodes}
    return sel.choice[order[0]], info


def construct_alt(puzzle: Puzzle, K: int = 128, nalt: int = 1, mode: str = "exact", window: int = 3,
                  width: int = 8, pwidth: int = 2, depth: int = 10, beta: float = 7.0, awidth: int = 8,
                  slack: int = 2, stats: dict | None = None, cpu_cap: float | None = None) -> Pool:
    """split_beam.construct (seed None, ctg bits) with per-round alternative selection. See module doc."""
    t0 = time.process_time()
    pool = Pool(puzzle, K)
    targets = frozenset(puzzle.targets)
    rem = set(puzzle.targets) - pool.starts
    st = stats if stats is not None else {}
    for k in ("rounds", "rounds_alt", "rounds_multi", "rounds_dev", "rounds_jointgain", "proxy_saved",
              "nopts", "max_nodes", "not_optimal", "shared_window"):
        st.setdefault(k, 0)
    while rem:
        if cpu_cap is not None and time.process_time() - t0 > cpu_cap:
            raise CpuCap(puzzle.id)
        if pool.dirty:
            pool.build()
        prices = []
        for t in sorted(rem):
            c, steps = plan_target(pool, t, width=pwidth, depth=depth, beta=beta, nprod=3)
            prices.append((c, t, steps))
        c, t, steps = min(prices, key=lambda x: (x[0], x[1]))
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
        st["rounds"] += 1
        chosen_new = None
        if c > 1:
            st["rounds_alt"] += 1
            order = [t]
            lists = {t: alternatives(pool, t, steps, nalt, targets, awidth, depth, beta, slack)}
            if window > 1:
                for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
                    if len(order) >= window:
                        break
                    if u == t or su is None:
                        continue
                    if cu > 1 and width > pwidth:      # same per-target plan construct would use for u now
                        c2, s2 = plan_target(pool, u, width=width, depth=depth, beta=beta)
                        if s2 is not None and c2 < cu:
                            su = s2
                    lu = alternatives(pool, u, su, nalt, targets, awidth, depth, beta, slack)
                    if lu[0][1] and lu[0][1][-1][0] == u:
                        order.append(u)
                        lists[u] = lu
            st["nopts"] += len(lists[t])
            if len(lists[t]) > 1:
                st["rounds_multi"] += 1
            sets = [frozenset(s[0] for _, N in lists[g] for s in N) for g in order]
            if any(sets[i] & sets[j] for i in range(len(sets)) for j in range(i + 1, len(sets))):
                st["shared_window"] += 1
            if len(lists[t]) > 1:
                opt, info = select_window(fixture_for(pool, puzzle, lists), order, mode)
                st["max_nodes"] = max(st["max_nodes"], info["nodes"])
                if info["status"] != "exhaustive_restricted_optimum" and mode == "exact":
                    st["not_optimal"] += 1
                if info["chosen"] < info["greedy"]:
                    st["rounds_jointgain"] += 1
                    st["proxy_saved"] += info["greedy"] - info["chosen"]
                anchor_src = sum(len(lists[g]) for g in sorted(lists) if g < t)   # fixture plans are goal-sorted
                if opt.src != anchor_src:
                    chosen_new = opt.steps
                    st["rounds_dev"] += 1
        if chosen_new is None:
            new = materialise(pool, steps)
        else:
            new = []
            for r, op, a, b in chosen_new:
                pool.add(r, (op, a, b), new)
        used = set(new) | {t}
        for v in list(new):
            d = pool.defs[v]
            used.update(x for x in (d[1], d[2]) if x in pool.V)
        pool.touch(used)
        rem -= set(new)
        rem.discard(t)
    return pool


def program_of(puzzle: Puzzle, pool: Pool) -> tuple[Program | None, dict]:
    """Squeeze into the real registers and verify; returns (program or None, info with 'values')."""
    info: dict = {}
    prog = squeeze(puzzle, pool.defs, pool.pos, info)
    if prog is not None:
        check_program(puzzle, prog)
    return prog, info


def control_pool(puzzle: Puzzle, K: int = 128, seed: int | None = None) -> Pool:
    return construct(puzzle, K, seed=seed)
