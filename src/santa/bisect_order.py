"""Bisection target order (user's idea; report/bisect_order.md).

Sort the targets, build the smallest, then the largest, then the median of the
open interval, then recurse on both halves (breadth first). Each new target is
planned from ALL current register values, exactly like ``cheapest_next`` (v2):
a small-budget Planner price, re-planned at full budget when the price is > 2.
The order only decides WHICH target is built next; the two built endpoints of
its interval are simply among the operands the Planner may use.

Variants (``variant``):
  "pure"   midpoint by rank, intervals breadth first (``dfs=True``: depth first)
  "nbr"    each interval builds the cheapest of rank-midpoint +- ``w`` positions
  "ends"   smallest, largest, then the v2 cheapest-next loop for the rest
  "log"    midpoint in log scale (target nearest the geometric mean of the ends)
``force1`` (default True): before every step, build any remaining target that is
one instruction away (cost 1 is optimal for it; v2 and P5 do the same).
``anchors``: also try explicit bracket plans t = hi - d / lo + d with d planned
recursively (the Planner only tries hi - d for d <= t/2), keep the shorter.

``pulse``: P5-style search (clone_machine / complete_from from p5_pulse_order)
over orders NEAR the bisection order. A state is (machine, queue of open
intervals); a child builds the chosen midpoint of one of the first ``W`` open
intervals (cheapest ``k`` by price), so the bisection order is the first
(priority) branch everywhere. Each queued state is completed with the fixed
bisection order; psi = g + completion length; prune when g + |remaining| >= UB
and on repeated (values, remaining) with no smaller g. Incumbent: the shorter
of the bisection program and v2.
"""
from __future__ import annotations

import heapq
import math
import time

from .cheapest_next import solve as v2_solve
from .cheapest_next import tree_cost
from .io import Program, Puzzle
from .p5_pulse_order import clone_machine, complete_from, leaves, root_machine
from .solver import Machine, Planner
from .verify import InvalidProgram, check_program


class _Deadline(Exception):
    pass


def _consistent(node) -> bool:
    """Every value in the DAG has one definition (Machine.emit_tree needs this)."""
    seen: dict[int, object] = {}
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, int):
            continue
        old = seen.get(n[3])
        if old is not None:
            if old is not n and old != n:
                return False
            continue
        seen[n[3]] = n
        stack += [n[1], n[2]]
    return True


def _anchor_plan(planner: Planner, t: int, lo, hi):
    """Bracket plans t = hi - d and t = lo + d (d planned by the Planner search)."""
    out = []
    for a, op in ((hi, "-"), (lo, "+")):
        if a is None or a not in planner.S:
            continue
        d = a - t if op == "-" else t - a
        if d <= 0:
            continue
        try:
            sub = planner.plan(d)
        except RecursionError:
            continue
        node = (op, a, sub, t)
        if _consistent(node):
            out.append(node)
    return out


def plan_target(S: set, limit: int, t: int, budget: int, score_budget: int, beam: int,
                lo=None, hi=None, anchors: bool = False, pricer: Planner | None = None):
    """v2's plan for one target: cheap price, full replan when > 2 (+ bracket plans)."""
    pricer = pricer or Planner(S, limit, budget=score_budget, beam=beam)
    node = pricer.plan(t)
    c = tree_cost(node)
    if c > 2:
        full = Planner(S, limit, budget=budget, beam=beam)
        n2 = full.plan(t)
        if tree_cost(n2) < c:
            node, c = n2, tree_cost(n2)
        if anchors:
            for n3 in _anchor_plan(full, t, lo, hi):
                if tree_cost(n3) < c:
                    node, c = n3, tree_cost(n3)
    return node, c


class BState:
    """Machine + sorted targets + queue of open intervals (indices into T)."""
    __slots__ = ("m", "T", "queue")

    def __init__(self, m: Machine, T: list, queue: list):
        self.m, self.T, self.queue = m, T, queue

    def clone(self) -> "BState":
        return BState(clone_machine(self.m), self.T, list(self.queue))


def _log(stats, m: Machine, t: int, node, cost: int, lo, hi, kind: str):
    if stats is None:
        return
    S = m.values
    lv = leaves(node) if not isinstance(node, int) else frozenset()
    built = {x for x in S if x in stats["_targets"]}
    stats["per_target"].append({
        "t": t, "cost": cost, "kind": kind, "step": len(m.program),
        "lo_in": lo in S if lo is not None else None, "hi_in": hi in S if hi is not None else None,
        "lo_leaf": lo in lv if lo is not None else None, "hi_leaf": hi in lv if hi is not None else None,
        "tgt_leaf": bool(lv & built), "rank": stats["_rank"].get(t),
    })


def _build(st: BState, t: int, node, cost, lo, hi, kind, stats):
    _log(stats, st.m, t, node, cost, lo, hi, kind)
    st.m.emit_tree(node)


def _force1(st: BState, limit, beam, stats):
    m = st.m
    while m.remaining:
        P = Planner(m.values, limit, budget=0, beam=beam).P
        t = next((t for t in sorted(m.remaining) if t in P), None)
        if t is None:
            return
        _build(st, t, P[t], 1, None, None, "force1", stats)


def _choose(st: BState, i: int, j: int, variant: str, w: int, pricer_box: list,
            budgets) -> int:
    """Index of the target to build for interval (i, j) (i < m < j)."""
    T = st.T
    mid = (i + j) // 2
    if variant == "log":
        g = (math.log(T[i]) + math.log(T[j])) / 2
        return min(range(i + 1, j), key=lambda k: (abs(math.log(T[k]) - g), abs(k - mid)))
    if variant == "nbr":
        cands = [k for k in range(mid - w, mid + w + 1) if i < k < j and T[k] in st.m.remaining]
        if len(cands) <= 1:
            return cands[0] if cands else mid
        if pricer_box[0] is None:
            _, score_budget, beam = budgets
            pricer_box[0] = Planner(st.m.values, st.m.puzzle.value_limit, budget=score_budget, beam=beam)
        pr = pricer_box[0]
        return min(cands, key=lambda k: (tree_cost(pr.plan(T[k])), abs(k - mid)))
    return mid


def init_state(puzzle: Puzzle, budgets, anchors=False, force1=True, stats=None) -> BState:
    m = root_machine(puzzle)
    T = sorted(set(puzzle.targets))
    st = BState(m, T, [])
    if stats is not None:
        stats.setdefault("per_target", [])
        stats["_targets"] = set(T)
        stats["_rank"] = {t: k for k, t in enumerate(T)}
    budget, score_budget, beam = budgets
    limit = puzzle.value_limit
    if force1:
        _force1(st, limit, beam, stats)
    for k, kind in ((0, "lo"), (len(T) - 1, "hi")):
        t = T[k]
        if t in m.remaining:
            lo = T[0] if kind == "hi" else None
            node, c = plan_target(m.values, limit, t, budget, score_budget, beam, lo=lo,
                                  anchors=anchors)
            _build(st, t, node, c, lo, None, kind, stats)
        if force1:
            _force1(st, limit, beam, stats)
    if len(T) > 2:
        st.queue = [(0, len(T) - 1)]
    return st


def step(st: BState, qi: int, variant: str, w: int, budgets, anchors: bool, force1: bool,
         dfs: bool, stats=None, mk: int | None = None, pricer_box=None) -> None:
    """Pop interval st.queue[qi], build its chosen target (if still needed), split it."""
    i, j = st.queue.pop(qi)
    limit = st.m.puzzle.value_limit
    if pricer_box is None:
        pricer_box = [None]
    k = mk if mk is not None else _choose(st, i, j, variant, w, pricer_box, budgets)
    t = st.T[k]
    if t in st.m.remaining:
        budget, score_budget, beam = budgets
        lo, hi = st.T[i], st.T[j]
        node, c = plan_target(st.m.values, limit, t, budget, score_budget, beam, lo=lo, hi=hi,
                              anchors=anchors, pricer=pricer_box[0])
        _build(st, t, node, c, lo, hi, "mid", stats)
        if force1:
            _force1(st, limit, budgets[2], stats)
    halves = [(i, k), (k, j)]
    halves = [h for h in halves if h[1] - h[0] > 1]
    if dfs:
        st.queue[0:0] = halves  # left half first
    else:
        st.queue.extend(halves)


def finish(st: BState, variant: str, w: int, budgets, anchors: bool, force1: bool, dfs: bool,
           stats=None, deadline: float | None = None) -> BState:
    """Complete st in place with the fixed order."""
    if variant == "ends":
        budget, score_budget, beam = budgets
        complete_from(st.m, budget=budget, score_budget=score_budget, beam=beam, lazy=False)
        return st
    while st.queue and st.m.remaining:
        if deadline is not None and time.time() > deadline:
            raise _Deadline
        step(st, 0, variant, w, budgets, anchors, force1, dfs, stats)
    # safety: anything still missing (cannot happen: every index is some midpoint)
    if st.m.remaining:
        complete_from(st.m, budget=budgets[0], score_budget=budgets[1], beam=budgets[2], lazy=False)
    return st


def solve(puzzle: Puzzle, variant: str = "pure", w: int = 2, force1: bool = True,
          anchors: bool = False, dfs: bool = False, budget: int = 1000, score_budget: int = 300,
          beam: int = 3, stats: dict | None = None) -> Program:
    budgets = (budget, score_budget, beam)
    st = init_state(puzzle, budgets, anchors=anchors, force1=force1, stats=stats)
    finish(st, variant, w, budgets, anchors, force1, dfs, stats)
    return st.m.program


# --------------------------------------------------------------------------- #
# Pulse over orders near the bisection order
# --------------------------------------------------------------------------- #
def pulse(puzzle: Puzzle, time_limit: float = 8.0, variant: str = "pure", W: int = 4, k: int = 3,
          delta: int = 2, force1: bool = True, anchors: bool = False, dfs: bool = False,
          budget: int = 1000, score_budget: int = 300, beam: int = 3,
          comp_budget: int = 150, comp_score_budget: int = 50, child_score_budget: int = 100,
          with_v2: bool = True, stats: dict | None = None) -> Program:
    t0 = time.time()
    deadline = t0 + time_limit
    st_ = stats if stats is not None else {}
    for key in ("pops", "children", "completions", "improvements", "prune_bound", "prune_tt",
                "deadline"):
        st_.setdefault(key, 0)
    full = (budget, score_budget, beam)
    cheap = (comp_budget, comp_score_budget, beam)
    best = solve(puzzle, variant=variant, force1=force1, anchors=anchors, dfs=dfs,
                 budget=budget, score_budget=score_budget, beam=beam)
    st_["bisect"] = len(best)
    if with_v2:
        v2 = v2_solve(puzzle, budget=budget, score_budget=score_budget, beam=beam)
        st_["v2"] = len(v2)
        if len(v2) < len(best):
            best = v2
    UB = len(best)
    limit = puzzle.value_limit
    tt: dict = {}
    Q: list = []
    tick = 0

    def complete(s: BState) -> int:
        nonlocal best, UB
        c = s.clone()
        finish(c, variant, 2, cheap, anchors, force1, dfs, None, deadline)
        st_["completions"] += 1
        L = len(c.m.program)
        if L < UB:
            try:
                check_program(puzzle, c.m.program)
            except InvalidProgram:
                return L
            best, UB = list(c.m.program), L
            st_["improvements"] += 1
        return L

    def ok(s: BState) -> bool:
        g = len(s.m.program)
        if g + len(s.m.remaining) >= UB:
            st_["prune_bound"] += 1
            return False
        key = (frozenset(s.m.where), frozenset(s.m.remaining))
        if tt.get(key, 1 << 30) <= g:
            st_["prune_tt"] += 1
            return False
        tt[key] = g
        return True

    def children(s: BState):
        """Chosen midpoints of the first W open intervals; cheapest k by price
        (the queue head, i.e. the bisection order itself, is always kept)."""
        pr = Planner(s.m.values, limit, budget=child_score_budget, beam=beam)
        box = [pr]
        opts = []
        for qi in range(min(W, len(s.queue))):
            i, j = s.queue[qi]
            mk = _choose(s, i, j, variant, 2, box, full)
            t = s.T[mk]
            c = tree_cost(pr.plan(t)) if t in s.m.remaining else 0
            opts.append((c, qi != 0, qi, mk))
        opts.sort()
        head = [o for o in opts if o[2] == 0]
        sel = opts[:k]
        if head and head[0] not in sel:
            sel = sel[:k - 1] + head
        out = []
        for _, _, qi, mk in sel:
            ch = s.clone()
            step(ch, qi, variant, 2, full, anchors, force1, dfs, None, mk=mk)
            st_["children"] += 1
            out.append(ch)
        return out

    def dfs_(s: BState, depth: int, left: int):
        nonlocal tick
        if time.time() > deadline:
            raise _Deadline
        if not s.m.remaining or not s.queue:
            if not s.m.remaining and len(s.m.program) < UB:
                complete(s)
            return
        if left == 0:
            psi = complete(s)
            tick += 1
            heapq.heappush(Q, (psi, -depth, tick, s))
            return
        for ch in children(s):
            if ok(ch):
                dfs_(ch, depth + 1, left - 1)

    try:
        root = init_state(puzzle, full, anchors=anchors, force1=force1)
        if root.m.remaining and len(root.m.program) + len(root.m.remaining) < UB:
            st_["pops"] += 1
            dfs_(root, 0, delta)
        while Q:
            _, nd, _, s = heapq.heappop(Q)
            if len(s.m.program) + len(s.m.remaining) >= UB:
                st_["prune_bound"] += 1
                continue
            st_["pops"] += 1
            dfs_(s, -nd, delta)
    except _Deadline:
        st_["deadline"] += 1
    except Exception as e:  # noqa: BLE001  never worse than the incumbent
        st_["error"] = f"{type(e).__name__}: {e}"[:200]
    st_["queue_left"] = len(Q)
    st_["time"] = time.time() - t0
    check_program(puzzle, best)
    return best


# registry-friendly entry points
def bisect_order(p: Puzzle) -> Program:
    return solve(p, variant="pure")


def bisect_pulse(p: Puzzle) -> Program:
    return pulse(p, time_limit=8.0)
