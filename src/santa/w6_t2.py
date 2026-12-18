"""Wave 6 lane T2: offline expert computational scaling (stem w6_t2).

Question: how many usable, physically aligned corrections does extra Pulse time buy?

Frozen design (see docs/plans/w6_t2_manifest.json):
- Data: the nine fit-development IDs only. At each parent: the root and its unchanged-builder successor
  (apply(root, builder_step(root))). These are builder snapshots for calibration, NOT student-visited DAgger states.
- Pair at a state: the baseline plan (builder_step) vs the first legal nonbaseline option of the Wave 5 menu
  (GroupGenerator, menu_max 8) in ascending ``menu_key`` = sha256 of canonical ordered writes plus sorted covers.
- Common residual group G = union over both plans of w5_teacher._plan_group at the pre-decision state (declared
  covers, meta group, and remaining targets the plan actually writes; all within the state's remaining targets).
  Empty or more than GROUP_MAX targets -> unsupported (kept in every denominator).
- Charged cost of an action a: C_a = k_a + |G \\ values(s'_a)| + H_G(s'_a), where H_G is the minimum number of
  non-G helper writes (helper_pulse.decide, relaxed, unrestricted values). Interval [lo, hi]; hi = None (infinite)
  when no witness was found.
- Separation: exact values that differ, or strictly disjoint intervals. Equal exact values = certified tie.
  Anything else = unresolved. The smaller upper bound is never a winner.
Group proofs are conditional, relaxed-group costs. They are never full-program labels and never go into a
full-program training set. No fitting happens here.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from . import w5_contract as W

STEM = "w6_t2"
DEV_IDS = ("practice_0075", "practice_0158", "practice_0111", "practice_0094", "practice_0046",
           "practice_0059", "practice_0007", "practice_0060", "practice_0012")
MENU_CAPS = {"menu_max": 8}
GROUP_MAX = 4
TIERS = (2.0, 10.0, 30.0, 120.0)
KMAX = 12                       # helper budgets 0..KMAX explored by iterative deepening
MAX_NODES = 10 ** 12            # non-binding: only the deadline differs between tiers
LNS_SEEDS = (0, 1, 2)
LNS_CPU_S = 10.0


# ----------------------------------------------------------------------------------------------- data
def load_dev(path) -> dict:
    """Return {id: Puzzle} for the nine dev IDs only (rows of other IDs are dropped unread beyond the id)."""
    from .io import load_puzzles
    out = {p.id: p for p in load_puzzles(path) if p.id in DEV_IDS}
    miss = [i for i in DEV_IDS if i not in out]
    if miss:
        raise W.ContractError(f"missing dev ids {miss}")
    return out


def menu_key(plan: W.Plan) -> str:
    """FROZEN: sha256 of canonical ordered writes (operand order kept, canon_write) plus sorted covers."""
    obj = {"writes": [list(W.canon_write(w)) for w in plan.writes], "covers": sorted(int(t) for t in plan.covers)}
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def plan_legality(state: W.State, plan: W.Plan):
    """None if legal, else the exclusion reason (no exception escapes)."""
    try:
        W.check_plan(state, plan)
    except W.ContractError as e:
        return f"check_plan: {e}"
    try:
        if not W.is_alternative_shape(plan, state):
            return f"illegal shape ({plan.kind}, {len(plan.writes)} writes)"
    except W.ContractError as e:
        return f"shape check: {e}"
    return None


def select_pair(state: W.State, menu, base: W.Plan) -> dict:
    """Baseline vs first legal nonbaseline option in ascending menu_key. Records every exclusion."""
    opts, excl = [], []
    for p in menu:
        key = menu_key(p)
        if p.kind == "baseline" or p.plan_id == base.plan_id:
            if p.plan_id != base.plan_id:
                excl.append({"plan_id": p.plan_id, "menu_key": key, "reason": "kind baseline but not builder_step"})
            continue
        why = plan_legality(state, p)
        if why is not None:
            excl.append({"plan_id": p.plan_id, "menu_key": key, "reason": why})
            continue
        opts.append((key, p))
    opts.sort(key=lambda x: x[0])
    return {"alt": opts[0][1] if opts else None, "alt_key": opts[0][0] if opts else None,
            "n_legal_nonbaseline": len(opts), "exclusions": excl,
            "order": [k for k, _ in opts]}


def residual_group(state: W.State, plans) -> list:
    from .w5_teacher import _plan_group
    g = set()
    for p in plans:
        g |= set(_plan_group(p, state))
    return sorted(g)


# ----------------------------------------------------------------------------------------------- proof query
def helper_interval(values, G, limit, cap_s: float, kmax: int = KMAX, max_nodes: int = MAX_NODES) -> dict:
    """One fresh Pulse query (no shared cache): H_G(values) interval. hi None = no witness (unbounded)."""
    from .helper_pulse import decide
    from .pulse_types import FEASIBLE, INFEASIBLE, Limits, Query
    values = frozenset(int(v) for v in values)
    G = frozenset(int(t) for t in G)
    if G <= values:
        return {"lo": 0, "hi": 0, "status": "trivial", "reason": "group already available", "cpu": 0.0,
                "wall": 0.0, "nodes": 0, "witness": []}
    q = Query(values, G, G, int(limit))
    lim = Limits(deadline=time.monotonic() + cap_s, max_nodes=max_nodes)
    c0, w0 = time.process_time(), time.monotonic()
    d = decide(q, kmax, lim)
    cpu, wall = time.process_time() - c0, time.monotonic() - w0
    wit = []
    if d.status == FEASIBLE:
        helpers = sum(1 for r in d.recipes if r.result not in G)
        lb = d.helper_lb if d.helper_lb is not None else 0
        lo, hi = min(lb, helpers), helpers
        wit = [list(r) for r in d.recipes]
    elif d.status == INFEASIBLE:
        lo, hi = kmax + 1, None
    else:
        lo, hi = d.exhausted + 1, None
    return {"lo": lo, "hi": hi, "status": d.status, "reason": d.reason, "cpu": round(cpu, 4),
            "wall": round(wall, 4), "nodes": lim.nodes, "exhausted": d.exhausted, "witness": wit}


def action_cost(state: W.State, plan: W.Plan, G, cap_s: float, kmax: int = KMAX, max_nodes: int = MAX_NODES) -> dict:
    """C = k + |G missing at s'| + H_G(s'), as an interval."""
    succ = W.apply(state, plan)
    k = len(plan.writes)
    miss = len(set(G) - set(succ.values))
    h = helper_interval(succ.values, G, state.limit, cap_s, kmax, max_nodes)
    lo = k + miss + h["lo"]
    hi = None if h["hi"] is None else k + miss + h["hi"]
    return {"k": k, "missing": miss, "H": [h["lo"], h["hi"]], "cost_lo": lo, "cost_hi": hi, **{f"q_{x}": h[x] for x in
            ("status", "reason", "cpu", "wall", "nodes", "exhausted", "witness") if x in h}}


def separate(a_lo, a_hi, b_lo, b_hi) -> dict:
    """Compare two cost intervals (hi None = +inf). Returns outcome in
    {'a' (a strictly cheaper), 'b', 'tie' (both exact and equal), 'unresolved'} and the certified margin."""
    if a_hi is not None and a_lo == a_hi and b_hi is not None and b_lo == b_hi:
        if a_lo == b_lo:
            return {"outcome": "tie", "margin_lo": 0}
        return {"outcome": "a" if a_lo < b_lo else "b", "margin_lo": abs(a_lo - b_lo)}
    if a_hi is not None and a_hi < b_lo:
        return {"outcome": "a", "margin_lo": b_lo - a_hi}
    if b_hi is not None and b_hi < a_lo:
        return {"outcome": "b", "margin_lo": a_lo - b_hi}
    return {"outcome": "unresolved", "margin_lo": None}


# ----------------------------------------------------------------------------------------------- physical
def replay_values(puzzle, prog) -> list:
    """Values written by the program, in order (register replay; check_program has validated it)."""
    regs = [None] * puzzle.registers
    for k, v in enumerate(puzzle.starting_values):
        regs[k] = v
    out = []
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = W._ap(op, a, b)
        regs[d] = v
        out.append(v)
    return out


def physical_branch(puzzle, state: W.State, plan: W.Plan, seeds=LNS_SEEDS, lns_cpu=LNS_CPU_S) -> dict:
    """Builder-complete apply(state, plan) (fresh Completion), allocate + check_program, then matched LNS."""
    from .value_lns import improve
    from .verify import check_program
    c0 = time.process_time()
    succ = W.apply(state, plan)
    comp = W.Completion()
    end = comp.complete(succ)
    prog, rec = W.finish(puzzle, end)
    finish_cpu = time.process_time() - c0
    vals = replay_values(puzzle, prog)
    vset = set(vals)
    committed = [w[3] for w in end.prefix]
    dropped = [v for v in committed if v not in vset]
    branch_vals = [w[3] for w in plan.writes]
    out = {"committed_writes": len(committed), "replayed_len": rec["replayed_len"], "program_sha": rec["program_sha"],
           "dropped_writes": len(dropped), "dropped_plan_writes": sum(1 for v in branch_vals if v not in vset),
           "rematerialised": len(vals) - len(set(vals)), "finish_cpu": round(finish_cpu, 4),
           "program": [list(i) for i in prog], "lns": []}
    for s in seeds:
        st: dict = {}
        c1, w1 = time.process_time(), time.monotonic()
        better = improve(puzzle, [list(i) for i in prog], time_limit=lns_cpu, seed=s, stats=st)
        cpu, wall = time.process_time() - c1, time.monotonic() - w1
        n = check_program(puzzle, better)
        out["lns"].append({"seed": s, "len": n, "program_sha": W.program_sha(better), "cpu": round(cpu, 4),
                           "wall": round(wall, 4), "cpu_wall_mismatch": abs(cpu - wall) > 0.1 * max(wall, 1e-9),
                           "errors": st.get("errors", 0), "program": [list(i) for i in better]})
    return out


# ----------------------------------------------------------------------------------------------- io helpers
def jl_read(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def jl_append(path, row: dict) -> None:
    with open(path, "a") as f:
        f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
