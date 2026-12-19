"""CG-2: owner-piece master on practice_0030 (owner comment 7875831193). Development only.

Owners are every activated value (targets are mandatory owners); a piece is one legal recipe
v = a op b, so every shared producer is charged exactly once. Master (integer, CP-SAT, 1
worker, seed 1):
    min  sum_v y_v
    s.t. sum_{r: res(r)=v} z_r = y_v        one definition per activated owner
         z_r <= y_a, z_r <= y_b              every consumer linked to its producer
         y_t = 1 for every target t not in S
         z_r => l_v >= l_a + 1, l_v >= l_b + 1   (integer levels: acyclicity)
Decode: chosen recipes -> path_relinking.realise (48 registers) -> check_program. Model cost is
sum y; physical cost is the replayed length.

Generator (stage B/C, control only). A0 = starts + every control value.
  rewiring   every recipe c = a op b with a, b in A0 for each control value c
  hubs       backward requirements: for each control value c and x in A0, the h not in A0 with
             c = h op x or c = x op h (h > 0, <= limit, exact division); score = number of
             distinct consumers c. Hubs with >= 2 consumers, ordered by score desc then h.
  produce h  one recipe from A0 if one exists (all, up to 4), else the U2 Pulse oracle
             (helper_pulse.decide, <= HUB_HELPERS helpers, HUB_CALL_S per call) from A0.
Hubs are added with their production chain and every consumer recipe, in batches of BATCH, and
the master is re-solved (hinted with the incumbent) until the CPU cap or <= STOP_AT.
  fixed     batches follow the fixed priority above
  adaptive  batches follow LP reduced cost: chain writes - sum of cover duals of the hub's
            consumers (HiGHS relaxation of the current pool without level constraints)
"""
from __future__ import annotations

import time

from .io import Puzzle
from .path_relinking import lift, realise
from .verify import check_program

OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
       "/": lambda a, b: a // b}
SEED = 1
BATCH = 150
MASTER_S = 60.0
HUB_HELPERS = 2
HUB_CALL_S = 0.05
STOP_AT = 111


def recipes_of(p: Puzzle, prog):
    defs, pos = lift(p, prog)
    return {(v, op, a, b) for v, (op, a, b) in defs.items()}, pos


def solve_master(p: Puzzle, recipes, hint=None, time_s=MASTER_S):
    from ortools.sat.python import cp_model
    S = set(p.starting_values)
    T = [t for t in set(p.targets) if t not in S]
    vals = {r[0] for r in recipes} | {x for r in recipes for x in (r[2], r[3])} | set(T)
    vals -= S
    vals = sorted(vals)
    m = cp_model.CpModel()
    y = {v: m.NewBoolVar(f"y{v}") for v in vals}
    lv = {v: m.NewIntVar(0, len(vals), f"l{v}") for v in vals}
    rec = sorted(recipes)
    z = []
    by = {v: [] for v in vals}
    for k, (v, op, a, b) in enumerate(rec):
        zk = m.NewBoolVar(f"z{k}")
        z.append(zk)
        by[v].append(zk)
        for x in (a, b):
            if x not in S:
                m.AddImplication(zk, y[x])
                if x == v:
                    m.Add(zk == 0)
                else:
                    m.Add(lv[v] >= lv[x] + 1).OnlyEnforceIf(zk)
    for v in vals:
        m.Add(sum(by[v]) == y[v]) if by[v] else m.Add(y[v] == 0)
    for t in T:
        m.Add(y[t] == 1)
    m.Minimize(sum(y.values()))
    if hint:
        hv = {v for v, _, _, _ in hint}
        for v in vals:
            m.AddHint(y[v], int(v in hv))
        hs = set(hint)
        for k, r in enumerate(rec):
            m.AddHint(z[k], int(r in hs))
    sol = cp_model.CpSolver()
    sol.parameters.num_workers = 1
    sol.parameters.random_seed = SEED
    sol.parameters.max_time_in_seconds = time_s
    st = sol.Solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None, sol.StatusName(st)
    chosen = [rec[k] for k in range(len(rec)) if sol.Value(z[k])]
    return chosen, (int(sol.ObjectiveValue()), int(sol.BestObjectiveBound())), sol.StatusName(st)


def decode(p: Puzzle, chosen, pos):
    defs = {v: (op, a, b) for v, op, a, b in chosen}
    prog = realise(p, defs, [pos])
    if prog is None:
        return None, None
    return prog, check_program(p, prog)


# ------------------------------------------------------------------ generator (control only)
def _inverse(c, x, limit):
    """(h, recipe) pairs with c = h op x or c = x op h (no trivial self-recipes)."""
    out = []
    if x == c:
        return out
    if c - x > 0:
        out.append((c - x, (c, "+", c - x, x)))
    if x - c > 0:
        out.append((x - c, (c, "-", x, x - c)))
    if c + x <= limit:
        out.append((c + x, (c, "-", c + x, x)))
    if x > 1 and c % x == 0:
        out.append((c // x, (c, "*", c // x, x)))
    if c * x <= limit and x > 1:
        out.append((c * x, (c, "/", c * x, x)))
    if c > 1 and x % c == 0 and x // c > 1:
        out.append((x // c, (c, "/", x, x // c)))
    return [(h, r) for h, r in out if h != c]


def generate(p: Puzzle, control, stats):
    S = set(p.starting_values)
    base, pos = recipes_of(p, control)
    A0 = S | {r[0] for r in base}
    limit = p.value_limit
    rewired = set(base)
    hubs = {}
    for c in sorted(A0 - S):
        for x in sorted(A0):
            for h, r in _inverse(c, x, limit):
                if h in A0:
                    rewired.add(r)
                elif h > 0:
                    hubs.setdefault(h, {}).setdefault(c, []).append(r)
    stats["rewired_recipes"] = len(rewired) - len(base)
    multi = [(h, cs) for h, cs in hubs.items() if len(cs) >= 2]
    stats["hub_candidates_total"] = len(hubs)
    stats["hub_candidates_multi"] = len(multi)
    multi.sort(key=lambda hc: (-len(hc[1]), hc[0]))
    return base, pos, A0, rewired, multi


def produce(p: Puzzle, h, A0, stats):
    from .helper_pulse import decide
    from .pulse_types import FEASIBLE, Limits, Query
    out = []
    for x in sorted(A0):
        for h2, r in _inverse(h, x, p.value_limit):
            if h2 in A0:
                out.append(r)
                if len(out) >= 4:
                    return out
    if out:
        return out
    stats["hub_oracle_calls"] += 1
    d = decide(Query(frozenset(A0), frozenset({h}), frozenset({h}), p.value_limit), HUB_HELPERS,
               Limits(deadline=time.monotonic() + HUB_CALL_S))
    if d.status != FEASIBLE:
        stats["hub_oracle_" + str(d.status)] = stats.get("hub_oracle_" + str(d.status), 0) + 1
        return None
    return [(x.result, x.op, x.left, x.right) for x in d.recipes]


def lp_duals(p: Puzzle, recipes):
    """Cover duals mu_v of the relaxed owner master (no level constraints), HiGHS."""
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import lil_matrix
    S = set(p.starting_values)
    T = {t for t in p.targets if t not in S}
    rec = sorted(recipes)
    vals = sorted(({r[0] for r in rec} | {x for r in rec for x in (r[2], r[3])} | T) - S)
    vi = {v: k for k, v in enumerate(vals)}
    nv, nr = len(vals), len(rec)
    # variables: y (nv), z (nr). min sum y.
    c = np.concatenate([np.ones(nv), np.zeros(nr)])
    rows = nv + 2 * nr
    A = lil_matrix((rows, nv + nr))
    b = np.zeros(rows)
    for k, (v, op, a, bb) in enumerate(rec):       # cover: y_v - sum z <= 0
        A[vi[v], k + nv] = -1.0
    for v in vals:
        A[vi[v], vi[v]] = 1.0
    row = nv
    for k, (v, op, a, bb) in enumerate(rec):       # link: z_r - y_x <= 0
        for x in (a, bb):
            if x not in S:
                A[row, nv + k] = 1.0
                A[row, vi[x]] -= 1.0
            row += 1
    bounds = [(1, 1) if v in T else (0, 1) for v in vals] + [(0, 1)] * nr
    res = linprog(c, A_ub=A.tocsr(), b_ub=b, bounds=bounds, method="highs")
    mu = {v: max(0.0, -res.ineqlin.marginals[vi[v]]) for v in vals}
    return mu, res.fun


def run_arm(p: Puzzle, control, arm, cpu_cap, log):
    """Stage B (fixed) or C (adaptive) from the control only. Returns a summary dict."""
    t0 = time.process_time()
    end = t0 + cpu_cap
    stats = {"hub_oracle_calls": 0}
    base, pos, A0, rewired, multi = generate(p, control, stats)
    pool = set(rewired)
    best_prog, best_len, first_le112 = None, check_program(p, control), None
    hint = sorted(base)
    added, remaining = 0, list(multi)
    produced_fail = 0
    it = 0
    while time.process_time() < end:
        it += 1
        if arm == "adaptive" and remaining:
            mu, lpv = lp_duals(p, pool)
            stats["lp_solves"] = stats.get("lp_solves", 0) + 1
            stats["lp_value_last"] = round(lpv, 3)
            remaining.sort(key=lambda hc: (-sum(mu.get(c, 0.0) for c in hc[1]), hc[0]))
        batch, remaining = remaining[:BATCH], remaining[BATCH:]
        for h, cs in batch:
            if time.process_time() > end:
                break
            chain = produce(p, h, A0, stats)
            if chain is None:
                produced_fail += 1
                continue
            pool.update(chain)
            for c, rs in cs.items():
                pool.update(rs)
            added += 1
        left = end - time.process_time()
        if left < 5:
            break
        tm = time.process_time()
        chosen, obj, status = solve_master(p, pool, hint, min(MASTER_S, left - 3))
        mcpu = time.process_time() - tm
        rec = dict(arm=arm, iter=it, hubs_added=added, hubs_unproduced=produced_fail,
                   pool=len(pool), status=status, model=obj, master_cpu=round(mcpu, 2),
                   cpu=round(time.process_time() - t0, 2))
        if chosen is not None:
            prog, L = decode(p, chosen, pos)
            rec["physical"] = L
            rec["schedule_fail"] = prog is None
            if prog is not None:
                hint = chosen
                if L < best_len:
                    best_prog, best_len = prog, L
                if L <= 112 and first_le112 is None:
                    first_le112 = round(time.process_time() - t0, 2)
                    rec["first_le112"] = first_le112
        log(rec)
        if best_len <= STOP_AT or not remaining:
            if not remaining:
                rec["exhausted"] = True
            break
    return dict(arm=arm, best_len=best_len, first_le112_cpu=first_le112,
                cpu=round(time.process_time() - t0, 2), stats=stats, hubs_added=added,
                hubs_unproduced=produced_fail, program=best_prog)
