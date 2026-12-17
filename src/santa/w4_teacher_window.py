"""Fixed-window teacher queries on real programs and whole-program reconstruction (stem w4_teacher).

Scope fixed_window: conditional on the physical entry register file, the values required after the window and the
suffix boundary. Availability is the *register values only* (a valid physical lower-bound projection; the
contract's relaxed projection also adds overwritten seen targets and would be weaker).
"""
from __future__ import annotations

import hashlib
import json
import time

from . import w4_contract as C
from .helper_pulse import decide
from .io import Program, Puzzle
from .path_relinking import closure, lift
from .pulse_types import FEASIBLE, INFEASIBLE, BudgetExceeded, Limits, Query
from .rank_schedule import recover_dag, schedule_squeeze
from .verify import check_program
from . import w4_teacher as T


def _ap(op, a, b):
    return a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b


def regs_before(puzzle: Puzzle, prog: Program, s: int):
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    seen = set(puzzle.starting_values)
    for op, i, j, d in prog[:s]:
        v = _ap(op, regs[i], regs[j])
        regs[d] = v
        seen.add(v)
    return regs, seen


def window_info(puzzle: Puzzle, prog: Program, s: int, e: int) -> dict:
    """Entry register file, window-defined values, required outputs (goals) and window arithmetic."""
    defs, pos = lift(puzzle, prog)
    regs, seen = regs_before(puzzle, prog, s)
    avail = frozenset(v for v in regs if v is not None)
    starts = set(puzzle.starting_values)
    targets = set(puzzle.targets) - starts
    win_vals = [v for v, p in pos.items() if s <= p < e]
    # reachable-only values (dead values are not required)
    nd, _ = recover_dag(puzzle, prog)
    later_ops = set()
    for u in nd:
        if pos[u] >= e:
            later_ops.update(nd[u][1:3])
    goals = sorted(v for v in win_vals if v in nd and v not in avail and (v in targets or v in later_ops))
    k = e - s
    h = k - len(goals)
    # register state after the window (identity of live-outs)
    regs_e, _ = regs_before(puzzle, prog, e)
    live = [[sl, v] for sl, v in enumerate(regs_e) if v is not None and v in goals]
    return dict(s=s, e=e, k=k, avail=avail, goals=goals, h=h, seen=seen, regs=regs, live_outs=live,
                suffix_uses=sorted(later_ops & (set(win_vals) | set(avail))), defs=defs, pos=pos)


def window_state(puzzle: Puzzle, prog: Program, wi: dict, kind: str, split="train") -> dict:
    pre = hashlib.sha256(json.dumps([list(i) for i in prog[:wi["s"]]]).encode()).hexdigest()
    return C.make_state(parent=puzzle.id, split=split, episode=0, step=wi["s"], prefix_hash=pre,
                        registers=wi["regs"], seen_targets=sorted(wi["seen"] & set(puzzle.targets)),
                        remaining_goals=sorted(set(puzzle.targets) - wi["seen"]), value_limit=puzzle.value_limit,
                        live_outs=wi["live_outs"], suffix_uses=wi["suffix_uses"],
                        free_slots=[i for i, v in enumerate(wi["regs"]) if v is None], local_goals=wi["goals"],
                        budget=wi["k"], scope="fixed_window")


def query_window(puzzle: Puzzle, wi: dict, max_nodes=400_000, deadline_s=15.0, ctr: T.Counters | None = None,
                 hmax: int = 3) -> T.Cert:
    """Is the incumbent window (k writes) optimal in this fixed-window scope? Asks decide() for a strictly
    shorter solution (helper budget h-1). EXACT when settled either way."""
    g, k, h = len(wi["goals"]), wi["k"], wi["h"]
    key = ("fixed_window", puzzle.id, wi["s"], wi["e"])
    ctr = ctr if ctr is not None else T.Counters()
    if h < 0:
        return T.Cert(T.UNKNOWN, "fixed_window", None, k, (), 0.0, 0, "window has fewer writes than goals (duplicates)",
                      "helper", key)
    if h == 0:
        return T.Cert(T.EXACT, "fixed_window", k, k, (), 0.0, 0, "every write is a required goal: no helper to remove",
                      "helper", key)
    if h > hmax:
        return T.Cert(T.UNKNOWN, "fixed_window", g, k, (), 0.0, 0, f"h_gt_{hmax}: not queried", "helper", key,
                      extra={"unresolved": "h_gt_3"})
    q = Query(frozenset(wi["avail"]), frozenset(wi["goals"]), frozenset(wi["goals"]), puzzle.value_limit)
    ctr.solves += 1
    lim = Limits(max_nodes=max_nodes, deadline=time.monotonic() + deadline_s)
    t0 = time.process_time()
    d = decide(q, h - 1, lim)
    cpu = time.process_time() - t0
    ctr.cpu += cpu
    nodes = d.stats.get("nodes", 0) if d.stats else 0
    if d.status == INFEASIBLE:
        ctr.exact += 1
        return T.Cert(T.EXACT, "fixed_window", k, k, (), cpu, nodes,
                      f"helper budgets 0..{h - 1} completely excluded: incumbent window optimal", "helper", key,
                      extra={"outcome": "optimal"})
    if d.status == FEASIBLE:
        w = len(d.recipes)
        helpers = sum(1 for r in d.recipes if r.result not in set(wi["goals"]))
        lb = d.helper_lb
        exact = lb is not None and lb == helpers
        ctr.exact += exact
        ctr.bounded += (not exact)
        return T.Cert(T.EXACT if exact else T.BOUNDED, "fixed_window", g + (lb if lb is not None else 0), w,
                      tuple(tuple(r) for r in d.recipes), cpu, nodes,
                      f"strictly shorter window: {w} < {k} writes ({helpers} helpers, lb {lb})", "helper", key,
                      extra={"outcome": "strict"})
    ctr.unknown_interrupted += 1
    ctr.aborted += 1
    ex = d.exhausted
    return T.Cert(T.BOUNDED if ex >= 0 else T.UNKNOWN, "fixed_window", g + ex + 1 if ex >= 0 else g, k, (), cpu, nodes,
                  f"interrupted ({d.reason}); helper budgets 0..{ex} excluded", "helper", key,
                  extra={"outcome": "unknown"})


def rebuild(puzzle: Puzzle, prog: Program, s: int, e: int, recs, restarts=40) -> dict:
    """Replace the window values by the witness in the lifted DAG, close, allocate with the common allocator and
    verify. recs None = identity (allocator control on the untouched DAG)."""
    defs, pos = lift(puzzle, prog)
    starts = set(puzzle.starting_values)
    roots = [t for t in puzzle.targets if t not in starts]
    nd_defs, nd_pos = dict(defs), dict(pos)
    if recs is not None:
        for v in [v for v, p in pos.items() if s <= p < e]:
            nd_defs.pop(v, None)
            nd_pos.pop(v, None)
        for idx, (op, l, r, z) in enumerate(recs):
            nd_defs[z] = (op, l, r)
            nd_pos[z] = s + (idx + 1) / (len(recs) + 1) * 0.99
    needed = closure(nd_defs, roots, starts, nd_pos)
    if needed is None:
        return dict(ok=False, reason="closure failed (missing definition or cycle)")
    nd = {v: nd_defs[v] for v in needed}
    info = {}
    t0 = time.process_time()
    try:
        out = schedule_squeeze(puzzle, nd, nd_pos, info, restarts=restarts)
    except Exception as ex:  # noqa: BLE001
        return dict(ok=False, reason=f"allocator failed: {ex!r}"[:200], cpu=time.process_time() - t0)
    cpu = time.process_time() - t0
    if out is None:
        return dict(ok=False, reason="allocator returned None", virtual=len(nd), cpu=cpu)
    try:
        n = check_program(puzzle, out)
    except Exception as ex:  # noqa: BLE001
        return dict(ok=False, reason=f"check_program: {ex}"[:200], virtual=len(nd), cpu=cpu)
    return dict(ok=True, program=[tuple(i) for i in out], physical=n, virtual=len(nd), used=info.get("used"),
                exact_fit=info.get("new_exact"), cpu=cpu)


def forced_window_q(puzzle: Puzzle, wi: dict, V: int, x: int, max_nodes=400_000, deadline_s=8.0) -> dict:
    """Forced first write with result x (new value) in a fixed window whose optimum V is proved (EXACT).
    Q = 1 + V(next), V(next) in {V-1, V} (adding a value never raises V, and V-1 is the least possible). Regret 0 iff
    some solution of V-1 writes exists from avail + {x}. Scope fixed_window, relaxed over register values."""
    avail2 = frozenset(wi["avail"]) | {x}
    goals = frozenset(wi["goals"])
    need = len(goals - avail2)
    b = (V - 1) - need
    if b < 0:
        return dict(status=T.EXACT, regret=1, minimiser=False, cpu=0.0, reason="fewer than needed writes remain")
    if need == 0 and V - 1 >= 0 and not (goals - avail2):
        return dict(status=T.EXACT, regret=0, minimiser=True, cpu=0.0, reason="all goals available after x")
    q = Query(avail2, goals, goals, puzzle.value_limit)
    t0 = time.process_time()
    d = decide(q, b, Limits(max_nodes=max_nodes, deadline=time.monotonic() + deadline_s))
    cpu = time.process_time() - t0
    if d.status == FEASIBLE:
        return dict(status=T.EXACT, regret=0, minimiser=True, cpu=cpu, reason="solution with V-1 writes after x",
                    witness=[list(r) for r in d.recipes])
    if d.status == INFEASIBLE:
        return dict(status=T.EXACT, regret=1, minimiser=False, cpu=cpu, reason=f"helper budgets 0..{b} excluded after x")
    return dict(status=T.BOUNDED, regret=None, minimiser=None, cpu=cpu, reason=f"interrupted: {d.reason}"[:120])


def _safe(op, a, b):
    """Result of a legal write or None."""
    if op == "+":
        v = a + b
    elif op == "-":
        v = a - b
    elif op == "*":
        v = a * b
    else:
        if b == 0 or a % b:
            return None
        v = a // b
    return v if v > 0 else None
