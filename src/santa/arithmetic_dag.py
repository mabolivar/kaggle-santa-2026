"""Optional finite arithmetic-DAG optimisation with CP-SAT (plan U6).

decide_dag(query, k, limits, *, W=None) -> Decision

Model over a finite value set W (starts at rank 0): per non-start value v an activity x[v] and a
rank in 1..|W|; per recipe e (operands and result in W) a selector y[e]; sum of selectors of v ==
x[v]; a selected recipe forces both operands active and rank(v) > rank(operand); every goal is
active; active values outside `free` (the paid helpers) <= k. A selected solution is expanded by
rank and re-evaluated independently (pulse_types.replay_recipes).

Two modes with different evidence:
  complete envelope (W=None): W = close(starts, free); k times W = close(W | F(W), free). Every
     value appearing in a witness with <= k helpers lies in W, so a definitive INFEASIBLE status
     excludes budget k in the relaxation (scope 'relaxed').
  restricted (W given): only this graph is searched; INFEASIBLE excludes this graph only (scope
     'restricted_dag'); a witness is still a valid relaxed witness.
Caps: 250 values, 10,000 recipes; on overflow the complete claim is abandoned (status unknown).
Solver: one worker thread. UNKNOWN / MODEL_INVALID / time limit without witness never prove
anything. Requires ortools (requirements-pulse-dag.txt); import is lazy.
"""
from __future__ import annotations

import time

from .arithmetic import close, enumerate_recipes, pair_results
from .pulse_types import (FEASIBLE, INFEASIBLE, RELAXED, RESTRICTED_DAG, UNKNOWN, Decision, Limits,
                          Query, Recipe, replay_recipes)

MAX_VALUES = 250
MAX_RECIPES = 10_000
MODEL_VERSION = "u6-v1"


def envelope(q: Query, k: int):
    W, _ = close(q.starts, q.free, q.limit)
    for _ in range(k):
        if len(W) > MAX_VALUES:
            return None
        W, _ = close(W | enumerate_recipes(W, q.limit).results(), q.free, q.limit)
    return W if len(W) <= MAX_VALUES else None


def decide_dag(query: Query, k: int, limits: Limits | None = None, *, W=None) -> Decision:
    try:
        from ortools.sat.python import cp_model
    except Exception as e:  # noqa: BLE001
        return Decision(UNKNOWN, RELAXED, k, None, (), -1, f"ortools unavailable: {e!r}", {})
    limits = limits or Limits()
    t0 = time.monotonic()
    restricted = W is not None
    scope = RESTRICTED_DAG if restricted else RELAXED
    if restricted:
        W = frozenset(W) | query.starts
    else:
        W = envelope(query, k)
        if W is None:
            return Decision(UNKNOWN, scope, k, None, (), -1, "envelope overflow (complete claim abandoned)",
                            {"build_s": round(time.monotonic() - t0, 4)})
    vals = sorted(W)
    if not query.goals <= W:
        if restricted:
            return Decision(INFEASIBLE, scope, k, None, (), -1, "goal outside W", {})
        # complete envelope misses a goal: no witness with <= k helpers exists
        return Decision(INFEASIBLE, scope, k, k + 1, (), k, "goal outside complete envelope", {})
    recipes = []
    for i, x in enumerate(vals):
        for y in vals[i:]:
            for r in pair_results(x, y, query.limit):
                if r.result in W and r.result not in query.starts:
                    recipes.append(r)
    if len(recipes) > MAX_RECIPES:
        return Decision(UNKNOWN, scope, k, None, (), -1, "recipe overflow", {"recipes": len(recipes)})
    build_s = time.monotonic() - t0
    m = cp_model.CpModel()
    n = len(vals)
    x = {v: (m.NewConstant(1) if v in query.starts else m.NewBoolVar(f"x{v}")) for v in vals}
    rank = {v: (m.NewConstant(0) if v in query.starts else m.NewIntVar(1, n, f"r{v}")) for v in vals}
    prod = {v: [] for v in vals}
    ys = []
    for e in recipes:
        y = m.NewBoolVar("")
        ys.append((y, e))
        prod[e.result].append(y)
        for a in (e.left, e.right):
            if a not in query.starts:
                m.AddImplication(y, x[a])
                m.Add(rank[e.result] > rank[a]).OnlyEnforceIf(y)
    for v in vals:
        if v in query.starts:
            continue
        m.Add(sum(prod[v]) == x[v])
    for g in query.goals:
        if g not in query.starts:
            m.Add(x[g] == 1)
    paid = [x[v] for v in vals if v not in query.starts and v not in query.free]
    m.Add(sum(paid) <= k)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.max_time_in_seconds = max(0.01, min(limits.remaining(), 3600.0))
    st = solver.Solve(m)
    stats = {"values": n, "recipes": len(recipes), "build_s": round(build_s, 4),
             "solve_s": round(solver.WallTime(), 4), "model": MODEL_VERSION,
             "solver_status": solver.StatusName(st)}
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        sel = [e for y, e in ys if solver.Value(y)]
        sel.sort(key=lambda e: solver.Value(rank[e.result]))
        replay_recipes(query.starts, sel, query.limit)          # independent re-evaluation
        h = sum(1 for e in sel if e.result not in query.free)
        return Decision(FEASIBLE, scope, k, None, tuple(sel), -1, f"CP-SAT witness, {h} helpers", stats)
    if st == cp_model.INFEASIBLE:
        if restricted:
            return Decision(INFEASIBLE, scope, k, None, (), -1, "graph W excludes budget k", stats)
        return Decision(INFEASIBLE, scope, k, k + 1, (), k, "complete envelope + INFEASIBLE", stats)
    return Decision(UNKNOWN, scope, k, None, (), -1, f"solver {solver.StatusName(st)}", stats)
