"""R5 allocation teacher (rank_physical): physical (48-register) consequences of construction decisions.

Opt-in research adapter. Uses split_beam / pulse_sbalt / virtual_registers / path_relinking / rank_manifest as
libraries only; no core file is changed.

Pieces
------
* ``peak_live(puzzle, defs, order, ...)``: register demand of ``path_relinking.emit`` on one topological order
  (same rules: starting values that are used later occupy a register, operands are freed at their last use before
  the destination is taken, values without a later use - e.g. final targets - free their register immediately).
  ``emit`` succeeds on ``order`` iff ``peak_live <= puzzle.registers`` (tested).
* ``squeeze_report(puzzle, defs, pos)``: the real ``virtual_registers.squeeze`` program plus fixed-DAG diagnostics:
  required closure size, exact-fit flag, which realise order fitted, peak live per order, extra writes
  (physical - closure) and rebuilds (re-productions of an already produced value), all re-checked with
  ``check_program``. ``None`` from squeeze is an *invalid* outcome, never a finite cost.
* ``candidate_actions(dec)``: at a decision snapshot, the anchor action, the U7-exact action (mirror of
  ``rank_manifest.run_loop``'s nalt=8 / exact / window=3 branch) and the frozen near-tied alternatives
  (``pulse_sbalt.alternatives`` slots 1 and 2), deduplicated by canonical recipe (``rank_manifest.action_defs``).
* ``features(pool, adefs, puzzle)``: pre-decision features only (no future liveness / closure / allocator outcome).
* ``pressure_choice``: the frozen fork-level pressure rule PR (see docs/plans/rank_physical-results.md, section
  "Pre-registration").
"""
from __future__ import annotations

import copy
from dataclasses import replace

from . import rank_manifest as rm
from .io import Program, Puzzle
from .path_relinking import closure, emit, kahn_order, target_order
from .pulse_sbalt import alternatives, fixture_for, select_window
from .verify import check_program
from .virtual_registers import squeeze

PR_THRESHOLD = 44          # frozen: fork-level pressure rule fires when prefix+anchor peak live >= 44 (48 - 4)
P96_THRESHOLD = 46         # frozen: program-level pressure retry fires when non-exact or fixed-DAG peak >= 46
NEAR_TIED_SLOTS = (1, 2)   # frozen: pulse_sbalt.alternatives slots used as near-tied alternatives (slack=2)


# ----------------------------------------------------------------------------------------- liveness
def peak_live(puzzle: Puzzle, defs, order, extra_live=()) -> int:
    """Max registers ``emit`` needs on ``order`` (count at the moment a destination is taken).

    extra_live: values kept live to the end in addition (used for prefix pressure estimates)."""
    last = {}
    for i, v in enumerate(order):
        _, a, b = defs[v]
        last[a] = i
        last[b] = i
    keep = set(extra_live)
    for v in keep:
        last[v] = len(order)
    live = set()
    for v in puzzle.starting_values:
        if v in last:
            live.add(v)
    peak = len(live)
    for i, v in enumerate(order):
        _, a, b = defs[v]
        for x in {a, b}:
            if last[x] == i:
                live.discard(x)
        peak = max(peak, len(live) + 1)
        if v in last and last[v] > i:
            live.add(v)
    return peak


def realise_orders(puzzle: Puzzle, nd: dict, pos) -> list:
    """The orders path_relinking.realise tries, in its order (pos_list = [pos])."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    needed = closure(nd, roots, starts)
    return [("kahn", kahn_order(nd, needed, starts, pos)),
            ("targets", closure(nd, target_order(puzzle, pos), starts, pos)),
            ("sorted", closure(nd, sorted(roots), starts))]


def rebuilds(puzzle: Puzzle, prog: Program) -> int:
    """Number of instructions that re-produce a value that was already produced (or was a start)."""
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    seen = set(puzzle.starting_values)
    n = 0
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = {"+": a + b, "-": a - b, "*": a * b, "/": a // b}[op]
        if v in seen:
            n += 1
        seen.add(v)
        regs[d] = v
    return n


def squeeze_report(puzzle: Puzzle, defs, pos) -> dict:
    """Fixed-DAG allocation report of virtual_registers.squeeze for one completed definition table."""
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    needed = closure(defs, roots, starts, pos)
    out = {"defs": len(defs), "closure": None, "exact_fit": None, "fit_order": None, "peaks": None,
           "peak_min": None, "physical": None, "extra": None, "rebuilds": None, "valid": False, "prog": None}
    if needed is None:
        return out
    nd = {v: defs[v] for v in needed}
    out["closure"] = len(needed)
    orders = realise_orders(puzzle, nd, pos)
    peaks = {name: peak_live(puzzle, nd, o) for name, o in orders}
    out["peaks"] = peaks
    out["peak_min"] = min(peaks.values())
    info: dict = {}
    prog = squeeze(puzzle, defs, pos, info)
    out["exact_fit"] = bool(info.get("exact_fit"))
    if out["exact_fit"]:
        out["fit_order"] = next(name for name, o in orders if emit(puzzle, nd, o) is not None)
    if prog is None:
        return out
    check_program(puzzle, prog)
    out.update(physical=len(prog), extra=len(prog) - len(needed), rebuilds=rebuilds(puzzle, prog), valid=True,
               prog=prog)
    return out


# ----------------------------------------------------------------------------------------- candidates
def u7_choice(dec: rm.Decision, nalt: int = 8, mode: str = "exact", window: int = 3):
    """Mirror of run_loop's nalt>1 branch on a deep copy. Returns (forced_action_or_None, lists_for_t, info).
    forced None means U7 keeps the anchor plan."""
    pool = copy.deepcopy(dec.pool)
    prm = dec.params
    targets = frozenset(dec.puzzle.targets)
    t, steps, prices = dec.t, dec.steps, dec.prices
    a = (prm["awidth"], prm["depth"], prm["beta"], prm["slack"])
    order = [t]
    lists = {t: alternatives(pool, t, steps, nalt, targets, *a)}
    if window > 1:
        for cu, u, su in sorted(prices, key=lambda x: (x[0], x[1])):
            if len(order) >= window:
                break
            if u == t or su is None:
                continue
            if cu > 1 and prm["width"] > prm["pwidth"]:
                from .split_beam import plan_target
                c2, s2 = plan_target(pool, u, width=prm["width"], depth=prm["depth"], beta=prm["beta"])
                if s2 is not None and c2 < cu:
                    su = s2
            lu = alternatives(pool, u, su, nalt, targets, *a)
            if lu[0][1] and lu[0][1][-1][0] == u:
                order.append(u)
                lists[u] = lu
    info = {"nlist": len(lists[t]), "window": len(order)}
    if len(lists[t]) > 1:
        opt, sinfo = select_window(fixture_for(pool, dec.puzzle, lists), order, mode)
        info.update(sinfo)
        anchor_src = sum(len(lists[g]) for g in sorted(lists) if g < t)
        if opt.src != anchor_src:
            return {"defs": [tuple(x) for x in opt.steps]}, lists[t], info
    return None, lists[t], info


def candidate_actions(dec: rm.Decision) -> tuple[list, dict]:
    """[(name, forced, adefs)] deduplicated by recipe: anchor, u7, alt1, alt2 (frozen slots). Plus info."""
    pool = dec.pool
    out = []
    seen = {}
    anc = rm.action_defs(pool, steps=dec.steps)
    out.append(("anchor", None, anc))
    seen[rm.chash(anc)] = "anchor"
    u7, lst, info = u7_choice(dec)
    names = {"u7": None}
    if u7 is not None:
        d = rm.action_defs(pool, defs=u7["defs"])
        h = rm.chash(d)
        if h in seen:
            names["u7"] = seen[h]
        else:
            seen[h] = "u7"
            out.append(("u7", u7, d))
            names["u7"] = "u7"
    else:
        names["u7"] = "anchor"
    for k, slot in enumerate(NEAR_TIED_SLOTS, 1):
        if slot >= len(lst):
            continue
        f = {"steps": lst[slot][0]}
        d = rm.action_defs(pool, steps=lst[slot][0])
        h = rm.chash(d)
        if h in seen:
            names[f"alt{k}"] = seen[h]
            continue
        seen[h] = f"alt{k}"
        out.append((f"alt{k}", f, d))
        names[f"alt{k}"] = f"alt{k}"
    info["alias"] = names
    return out, info


# ----------------------------------------------------------------------------------------- features
def prefix_order(pool) -> list:
    return [v for v, _ in sorted(pool.pos.items(), key=lambda kv: kv[1]) if v in pool.defs]


def features(puzzle: Puzzle, pool, rem, adefs) -> dict:
    """Pre-decision features of one action at one snapshot. Uses only the pool before the commitment and the
    action's own definitions. Named dict; rows store [values in FEATURE_NAMES order]."""
    defs = dict(pool.defs)
    order = prefix_order(pool)
    new = []
    for v, op, a, b in adefs:
        if v not in defs:
            defs[v] = (op, a, b)
            new.append(v)
    newset = set(new)
    rem_after = set(rem) - newset
    # live estimate: values defined so far that are still in the virtual register file and not yet consumed
    used = {x for v in order for x in defs[v][1:]}
    live_now = sum(1 for v in pool.V if v in pool.defs and v not in used)
    opnds = {x for v in new for x in defs[v][1:] if x not in newset}
    old_opnds = [x for x in opnds if x in pool.defs]
    fan = {}
    for v in new:
        for x in defs[v][1:]:
            fan[x] = fan.get(x, 0) + 1
    depth = {}
    for v in order + new:
        op, a, b = defs[v]
        depth[v] = 1 + max(depth.get(a, 0), depth.get(b, 0))
    ages = [pool.stamp - pool.V.get(x, 0) for x in opnds if x in pool.V]
    p_before = peak_live(puzzle, defs, order) if order else len(puzzle.starting_values)
    p_after = peak_live(puzzle, defs, order + new)
    tgt = set(puzzle.targets)
    return {
        "new_writes": len(new),
        "new_helpers": sum(1 for v in new if v not in tgt),
        "targets_hit": sum(1 for v in new if v in tgt),
        "added_deps": len(opnds),
        "old_defs_reused": len(old_opnds),
        "max_fanout": max(fan.values()) if fan else 0,
        "critical_depth": max((depth[v] for v in new), default=0),
        "max_operand_age": max(ages) if ages else 0,
        "live_now": live_now,
        "prefix_peak": p_before,
        "prefix_peak_after": p_after,
        "pressure_gap": puzzle.registers - p_after,
        "rem_after": len(rem_after),
        "defs_before": len(pool.defs),
    }


FEATURE_NAMES = ("new_writes", "new_helpers", "targets_hit", "added_deps", "old_defs_reused", "max_fanout",
                 "critical_depth", "max_operand_age", "live_now", "prefix_peak", "prefix_peak_after",
                 "pressure_gap", "rem_after", "defs_before")


# ----------------------------------------------------------------------------------------- frozen rules
def virtual_choice(cands: list[tuple[str, dict]]) -> str:
    """VR: fewest local new writes; ties -> candidate order (anchor, u7, alt1, alt2)."""
    return min(enumerate(cands), key=lambda kv: (kv[1][1]["new_writes"], kv[0]))[1][0]


def pressure_choice(cands: list[tuple[str, dict]], threshold: int = PR_THRESHOLD) -> str:
    """PR: anchor unless the anchor's prefix_peak_after >= threshold; then min (prefix_peak_after, new_writes,
    candidate order)."""
    anc = dict(cands)["anchor"]
    if anc["prefix_peak_after"] < threshold:
        return "anchor"
    return min(enumerate(cands), key=lambda kv: (kv[1][1]["prefix_peak_after"], kv[1][1]["new_writes"],
                                                 kv[0]))[1][0]


def with_registers(puzzle: Puzzle, n: int) -> Puzzle:
    """Synthetic register-count variant (sensitivity only; never a 48-slot result)."""
    return replace(puzzle, registers=n)


def candidates(dec: rm.Decision):
    """Online interface for R6: (actions, phi, base) at a run_loop decision.

    actions: forced dicts for run_loop's hook (anchor = {"steps": dec.steps}); phi: pre-decision feature vectors
    in FEATURE_NAMES order; base: candidate slot index (anchor = 0, then u7, alt1, alt2 after recipe
    deduplication), so argmin(base) is the control (anchor) action. Lower wins."""
    cands, _ = candidate_actions(dec)
    actions, phi, base = [], [], []
    for k, (name, forced, adefs) in enumerate(cands):
        actions.append(forced if forced is not None else {"steps": dec.steps})
        f = features(dec.puzzle, dec.pool, dec.rem, adefs)
        phi.append([f[n] for n in FEATURE_NAMES])
        base.append(float(k))
    return actions, phi, base
