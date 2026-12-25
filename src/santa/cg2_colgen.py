"""CG-2 proper column generation on the owner-piece (recipe) master. Development only.

Restricted master LP (HiGHS) over a recipe pool, values v outside S:
    min  sum_v y_v
    cover   sum_{r: res(r)=v} z_r - y_v >= 0                 mu_v  >= 0
    link    y_x - z_r >= 0     for each operand x of r, x not in S   pi_rx >= 0
    ground  sum_{r: res(r) in U, ops(r) disjoint from U} z_r - y_u >= 0   rho_Uu >= 0
            for strongly connected sets U of the LP support and u in U with a violation
            (lazy cycle cuts: a self-supporting set must be entered from outside)
    y_t = 1 for targets, 0 <= y, z <= 1
Columns are hub bundles: a value h (new or existing) with one producing recipe h = a op b over
values in the current LP support (or S), plus consumer recipes c = h op x / x op h for support
values c, x. Reduced cost of the bundle
    rc = [1 if h is new] - sum_{c in consumers} mu_c + (link duals of existing rows: 0 for new rows)
with consumers restricted to c with mu_c > 0 that are neither operands nor ancestors of h's
recipe (no circular inverse). Bundles with rc < -EPS enter, at most ADD_PER_ROUND per round,
most negative first, ties by h. When no bundle prices negative (within this generator) or
every PERIOD rounds, the integer master (CP-SAT, cg2_owner.solve_master) runs over the pool,
followed by realise + physical replay.
"""
from __future__ import annotations

import time

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from . import cg2_owner as own
from .verify import check_program

EPS = 1e-6
ADD_PER_ROUND = 25
PERIOD = 4
MASTER_S = 45.0
RESERVE = 100.0


def solve_lp(p, recipes, cuts):
    S = set(p.starting_values)
    T = {t for t in p.targets if t not in S}
    rec = sorted(recipes)
    vals = sorted(({r[0] for r in rec} | {x for r in rec for x in (r[2], r[3])} | T) - S)
    vi = {v: k for k, v in enumerate(vals)}
    nv, nr = len(vals), len(rec)
    R, Cc, D = [], [], []
    row = 0
    # cover rows (as <=: y_v - sum z <= 0)
    for k, (v, op, a, b) in enumerate(rec):
        R.append(vi[v]); Cc.append(nv + k); D.append(-1.0)
    for v in vals:
        R.append(vi[v]); Cc.append(vi[v]); D.append(1.0)
    row = nv
    link_rows = []
    for k, (v, op, a, b) in enumerate(rec):
        for x in {a, b}:
            if x not in S:
                R += [row, row]; Cc += [nv + k, vi[x]]; D += [1.0, -1.0]
                link_rows.append((k, x)); row += 1
    cut_rows = []
    ent_of = {}
    for (U, u) in cuts:
        ent = ent_of.get(U)
        if ent is None:
            ent = ent_of[U] = [k for k, r in enumerate(rec) if r[0] in U and r[2] not in U and r[3] not in U]
        R.append(row); Cc.append(vi[u]); D.append(1.0)
        for k in ent:
            R.append(row); Cc.append(nv + k); D.append(-1.0)
        cut_rows.append((U, u)); row += 1
    A = coo_matrix((D, (R, Cc)), shape=(row, nv + nr)).tocsr()
    c = np.concatenate([np.ones(nv), np.zeros(nr)])
    bounds = [(1, 1) if v in T else (0, 1) for v in vals] + [(0, 1)] * nr
    res = linprog(c, A_ub=A, b_ub=np.zeros(row), bounds=bounds, method="highs")
    m = res.ineqlin.marginals
    mu = {v: max(0.0, -m[vi[v]]) for v in vals}
    y = {v: res.x[vi[v]] for v in vals}
    z = {rec[k]: res.x[nv + k] for k in range(nr)}
    rho = {cut_rows[i]: max(0.0, -m[nv + len(link_rows) + i]) for i in range(len(cut_rows))}
    return res.fun, mu, y, z, rho


def separate(p, z, y, cuts):
    """Ground cuts for strongly connected sets of the LP support graph."""
    S = set(p.starting_values)
    adj = {}
    for (v, op, a, b), val in z.items():
        if val > EPS:
            for x in (a, b):
                if x not in S:
                    adj.setdefault(x, set()).add(v)
    # Tarjan SCC
    index, low, onst, st, out = {}, {}, set(), [], []
    counter = [0]

    def strong(v):
        stack = [(v, iter(adj.get(v, ())))]
        index[v] = low[v] = counter[0]; counter[0] += 1; st.append(v); onst.add(v)
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                stack.pop()
                if stack:
                    low[stack[-1][0]] = min(low[stack[-1][0]], low[node])
                if low[node] == index[node]:
                    comp = set()
                    while True:
                        w = st.pop(); onst.discard(w); comp.add(w)
                        if w == node:
                            break
                    if len(comp) > 1:
                        out.append(frozenset(comp))
            elif nxt not in index:
                index[nxt] = low[nxt] = counter[0]; counter[0] += 1; st.append(nxt); onst.add(nxt)
                stack.append((nxt, iter(adj.get(nxt, ()))))
            elif nxt in onst:
                low[node] = min(low[node], index[nxt])

    for v in list(adj):
        if v not in index:
            strong(v)
    new = []
    for U in out:
        ent = sum(val for r, val in z.items() if r[0] in U and r[2] not in U and r[3] not in U)
        for u in U:
            if y.get(u, 0) > ent + 1e-4 and (U, u) not in cuts:
                new.append((U, u))
    return new


def price(p, support, mu, defs_anc, existing_vals, stats, pool, rho):
    """Most negative hub bundles over the current support."""
    S = set(p.starting_values)
    avail = sorted(S | support)
    av = set(avail)
    limit = p.value_limit
    pos_mu = sorted(c for c in support if mu.get(c, 0) > EPS)
    rho_l = [(k, d) for k, d in rho.items() if d > EPS]
    cand = {}
    for c in pos_mu:
        for x in avail:
            for h, r in own._inverse(c, x, limit):
                cand.setdefault(h, {}).setdefault(c, r)
    bundles = []
    for h, cons in cand.items():
        prod = None
        for x in avail:                       # one recipe h = a op b over the support
            for h2, r in own._inverse(h, x, limit):
                if h2 in av:
                    a, b = r[2], r[3]
                    bad = {a, b} | defs_anc.get(a, set()) | defs_anc.get(b, set())
                    prod = (r, bad)
                    break
            if prod:
                break
        if h in av:
            prod = (None, defs_anc.get(h, set()) | {h})
        if prod is None:
            continue
        r_h, bad = prod
        # only columns not yet in the master; priced with current duals (new link rows at 0)
        good = {c: r for c, r in cons.items() if c not in bad and c != h and r not in pool}
        if r_h is not None and r_h in pool:
            r_h = None
        if not good:
            continue
        def col_rc(r):
            v, op, a, b = r
            return -mu.get(v, 0.0) - sum(d for (U, u), d in rho_l if v in U and a not in U and b not in U)
        rc = (0.0 if existing_vals.get(h, 0.0) > EPS else 1.0) + sum(col_rc(r) for r in good.values())
        if rc < -EPS:
            bundles.append((rc, h, r_h, good))
    stats["priced_candidates"] = stats.get("priced_candidates", 0) + len(cand)
    bundles.sort(key=lambda b: (b[0], b[1]))
    return bundles


def ancestors(recipes_defs, S):
    anc = {}

    def go(v, seen=()):
        if v in anc:
            return anc[v]
        if v in S or v not in recipes_defs:
            anc[v] = set()
            return anc[v]
        anc[v] = set()                       # cycle guard
        op, a, b = recipes_defs[v]
        s = {a, b} | go(a) | go(b)
        anc[v] = s
        return s
    for v in list(recipes_defs):
        go(v)
    return anc


def run(p, control, cpu_cap, log, stop_at=111):
    t0 = time.process_time()
    end = t0 + cpu_cap
    S = set(p.starting_values)
    base, pos = own.recipes_of(p, control)
    pool = set(base)
    cuts = []
    best_len, best_prog, first = check_program(p, control), None, None
    hint = sorted(base)
    stats = {}
    rnd = 0
    while time.process_time() < end:
        rnd += 1
        converged = False
        for _ in range(50):                   # LP + cut loop
            lp, mu, y, z, rho = solve_lp(p, pool, cuts)
            new = separate(p, z, y, set(cuts))
            if not new:
                converged = True
                break
            cuts += new
            if time.process_time() > end - RESERVE:
                break
        if time.process_time() > end - RESERVE:
            log(dict(round=rnd, lp=round(lp, 4), cuts=len(cuts), converged=converged, stop="cap_reserve",
                     cpu=round(time.process_time() - t0, 2)))
            break
        support = {v for v, val in y.items() if val > EPS}
        defs = {}
        for (v, op, a, b), val in sorted(z.items(), key=lambda kv: -kv[1]):
            if val > EPS and v not in defs:
                defs[v] = (op, a, b)
        anc = ancestors(defs, S)
        existing = y
        bundles = price(p, support, mu, anc, existing, stats, pool, rho)
        added = 0
        for rc, h, r_h, good in bundles[:ADD_PER_ROUND]:
            if r_h is not None:
                pool.add(r_h)
            pool.update(good.values())
            added += 1
        rec = dict(round=rnd, lp=round(lp, 4), cuts=len(cuts), converged=converged, pool=len(pool), negative=len(bundles),
                   added=added, best_rc=round(bundles[0][0], 4) if bundles else None,
                   top=[(round(b[0], 3), b[1], len(b[3])) for b in bundles[:3]],
                   cpu=round(time.process_time() - t0, 2))
        if added == 0 or rnd % PERIOD == 0:
            left = end - time.process_time() - RESERVE
            if left > 10:
                chosen, obj, status = own.solve_master(p, pool, hint, min(MASTER_S, left - 5))
                rec.update(master=status, model=obj)
                if chosen is not None:
                    prog, L = own.decode(p, chosen, pos)
                    rec["physical"] = L
                    if prog is not None:
                        hint = chosen
                        if L < best_len:
                            best_len, best_prog = L, prog
                        if L <= 112 and first is None:
                            first = round(time.process_time() - t0, 2)
                            rec["first_le112_cpu"] = first
        rec["frac_ops_top"] = [sum(1 for c, r in b[3].items() for x in (r[2], r[3]) if 0 < y.get(x, 1) < 1 - EPS)
                               for b in bundles[:3]]
        log(rec)
        if best_len <= stop_at or added == 0:
            break
    left = end - time.process_time() - 5
    if best_len > stop_at and left > 10:        # final integer master on the last pool
        chosen, obj, status = own.solve_master(p, pool, hint, min(90.0, left))
        fin = dict(final_master=status, model=obj, pool=len(pool), cpu=round(time.process_time() - t0, 2))
        if chosen is not None:
            prog, L = own.decode(p, chosen, pos)
            fin["physical"] = L
            if prog is not None and L < best_len:
                best_len, best_prog = L, prog
                if L <= 112 and first is None:
                    first = fin["first_le112_cpu"] = round(time.process_time() - t0, 2)
        log(fin)
    return dict(best_len=best_len, first_le112_cpu=first, rounds=rnd, cpu=round(time.process_time() - t0, 2),
                pool=len(pool), cuts=len(cuts), stats=stats, program=best_prog)
