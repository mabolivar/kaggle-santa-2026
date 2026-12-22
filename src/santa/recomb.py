"""Recipe recombination: candidate pool from several program lineages + CP-SAT neighbourhood search.

pool(p, programs, onestep_k)  -> (A, recipes_by_result)
    A = starts | all values of the programs | top one-step helper values.
    recipes_by_result[v] = list of (op, a, b) with a, b in A, v = a op b (every one-operation relation).
lns(p, prog, recipes, ...)    -> improved program (each accepted solution is realised in 48 registers and replayed)
"""
from __future__ import annotations

import random
import time

import numpy as np

from .path_relinking import lift, realise
from .verify import check_program


def values_of(p, prog):
    defs, _ = lift(p, prog)
    return set(defs)


def enum_recipes(p, A, results=None):
    """All v = a op b (a, b in A, v in results, default A), v positive <= limit, exact division."""
    lim = p.value_limit
    arr = np.array(sorted(A), dtype=np.int64)
    res = np.array(sorted(results if results is not None else A), dtype=np.int64)
    out = {}
    a = arr[:, None]
    b = arr[None, :]

    def hit(op, V, ok, comm=False):
        ia, ib = np.nonzero(ok)
        v = V[ia, ib]
        pos = np.searchsorted(res, v)
        pos[pos >= len(res)] = 0
        m = res[pos] == v
        for x, y, r in zip(ia[m], ib[m], v[m]):
            xa, xb = int(arr[x]), int(arr[y])
            if comm and xa > xb:
                continue
            r = int(r)
            if r == xa or r == xb:
                continue
            out.setdefault(r, []).append((op, xa, xb))

    hit("+", a + b, (a + b) <= lim, True)
    V = a - b
    hit("-", V, V > 0)
    f = a.astype(np.float64) * b.astype(np.float64)
    ok = f <= lim
    hit("*", np.where(ok, a * b, 0), ok, True)
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = (a % b == 0)
        V = np.where(ok, a // b, 0)
    hit("/", V, ok & (V > 0))
    return out


def one_step(p, A, Pvals, k):
    """helpers h not in A with v = h op x (x in A) for >=2 distinct v in Pvals; top k by count."""
    lim = p.value_limit
    cnt = {}
    Al = sorted(A)
    for c in Pvals:
        hs = set()
        for x in Al:
            if c - x > 0: hs.add(c - x)
            if x - c > 0: hs.add(x - c)
            if c + x <= lim: hs.add(c + x)
            if x > 1 and c % x == 0: hs.add(c // x)
            if x > 1 and c * x <= lim: hs.add(c * x)
            if c > 1 and x % c == 0 and x // c > 1: hs.add(x // c)
        for h in hs:
            if h not in A and 0 < h <= lim:
                cnt[h] = cnt.get(h, 0) + 1
    ranked = sorted((h for h in cnt if cnt[h] >= 2), key=lambda h: (-cnt[h], h))
    return ranked[:k], cnt


def build_pool(p, programs, base, onestep_k=300):
    S = set(p.starting_values)
    A = set(S)
    for pr in programs:
        A |= values_of(p, pr)
    Pv = values_of(p, base)
    H, cnt = one_step(p, A, Pv, onestep_k)
    A2 = A | set(H)
    rec = enum_recipes(p, A2)
    for s in S:
        rec.pop(s, None)
    return A2, rec, set(H)


# ------------------------------------------------------------------ neighbourhood search
def _depth(defs, S):
    d = {}
    def go(v):
        st = [v]
        while st:
            x = st[-1]
            if x in d or x in S:
                st.pop(); continue
            _, a, b = defs[x]
            pend = [y for y in (a, b) if y not in S and y not in d]
            if pend:
                st.extend(pend)
            else:
                d[x] = 1 + max([d[y] for y in (a, b) if y not in S] or [0])
                st.pop()
    for v in defs:
        go(v)
    return d


def _cluster(defs, pos, cons, rng, k):
    vals = list(defs)
    mode = rng.random()
    if mode < 0.3:                      # contiguous stretch of the program
        order = sorted(vals, key=lambda v: pos[v])
        i = rng.randrange(len(order))
        return set(order[i:i + k])
    seed = rng.choice(vals)
    if mode < 0.55:                     # a helper (many consumers) with its consumers first
        hubs = [v for v in vals if len(cons.get(v, ())) >= 2]
        if hubs:
            seed = rng.choice(hubs)
    F = {seed}
    fr = [seed]
    while fr and len(F) < k:
        x = fr.pop(rng.randrange(len(fr)))
        nb = [y for y in cons.get(x, ())] + [y for y in defs[x][1:] if y in defs]
        rng.shuffle(nb)
        for y in nb:
            if y not in F and len(F) < k:
                F.add(y); fr.append(y)
    return F


def solve_nbhd(p, defs, depth, F, rec, A, stats, time_s, plateau, seed, maxE=150):
    from ortools.sat.python import cp_model
    S = set(p.starting_values)
    T = {t for t in p.targets if t not in S}
    cons = {}
    for v, (_, a, b) in defs.items():
        for x in (a, b):
            cons.setdefault(x, set()).add(v)
    fixed = {v for v in defs if v not in F}
    # extra candidate values (not in current solution) feeding recipes of F values
    score = {}
    for v in F:
        for (_, a, b) in rec.get(v, ()):
            for x in (a, b):
                if x not in S and x not in defs:
                    score[x] = score.get(x, 0) + 1
    E = sorted(score, key=lambda x: (-score[x], x))[:maxE]
    # second hop: values feeding E
    if len(E) < maxE:
        s2 = {}
        for v in E:
            for (_, a, b) in rec.get(v, ()):
                for x in (a, b):
                    if x not in S and x not in defs and x not in score:
                        s2[x] = s2.get(x, 0) + 1
        E += sorted(s2, key=lambda x: (-s2[x], x))[:maxE - len(E)]
    var = list(F) + E
    vs = set(var)
    m = cp_model.CpModel()
    y = {v: m.NewBoolVar("") for v in var}
    Lmax = max(depth.values(), default=1) + len(var) + 2
    lv = {v: m.NewIntVar(0, Lmax, "") for v in var}
    zs, byv = [], {v: [] for v in var}
    for v in var:
        for r in rec.get(v, ()):
            _, a, b = r
            ok = True
            for x in (a, b):
                if x in S or x in vs or x in fixed:
                    continue
                ok = False
            if not ok or v in (a, b):
                continue
            z = m.NewBoolVar("")
            zs.append((v, r, z)); byv[v].append(z)
            for x in (a, b):
                if x in S: continue
                if x in vs:
                    m.AddImplication(z, y[x]); m.Add(lv[v] >= lv[x] + 1).OnlyEnforceIf(z)
                else:
                    m.Add(lv[v] >= depth[x] + 1).OnlyEnforceIf(z)
    for v in var:
        if byv[v]:
            m.Add(sum(byv[v]) == y[v])
        else:
            m.Add(y[v] == 0)
        if v in T:
            m.Add(y[v] == 1)
    for v in F:
        for c in cons.get(v, ()):
            if c in fixed:
                m.Add(y[v] == 1)
                m.Add(lv[v] <= depth[c] - 1)
    cur = len(F)
    obj = sum(y.values())
    cur_r = {(v, defs[v]) for v in F}
    if plateau:
        m.Add(obj <= cur)
        m.Add(sum(z for v, r, z in zs if (v, r) not in cur_r) >= 1)
    else:
        m.Add(obj <= cur - 1)
    m.Minimize(obj)
    for v in var:
        m.AddHint(y[v], int(v in F))
    for v, r, z in zs:
        m.AddHint(z, int((v, r) in cur_r))
    sol = cp_model.CpSolver()
    sol.parameters.num_workers = 1
    sol.parameters.random_seed = seed
    sol.parameters.max_time_in_seconds = time_s
    st = sol.Solve(m)
    name = sol.StatusName(st)
    stats[name] = stats.get(name, 0) + 1
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, len(var), len(zs)
    new = {v: d for v, d in defs.items() if v in fixed}
    for v, r, z in zs:
        if sol.Value(z):
            new[v] = r[:]  if False else (r[0], r[1], r[2])
    return new, len(var), len(zs)


def lns(p, prog, rec, A, seconds, seed=1, kmin=15, kmax=40, solve_s=2.0, plateau_p=0.15, log=None):
    rng = random.Random(seed)
    S = set(p.starting_values)
    best = prog
    cost = check_program(p, prog)
    st = {"iters": 0, "improved": 0, "plateau_acc": 0, "sched_fail": 0, "sched_ok": 0,
          "solved_proof": 0, "status": {}, "model_vars": 0, "model_z": 0, "t_solve": 0.0}
    t0 = time.process_time()
    while time.process_time() - t0 < seconds:
        defs, pos = lift(p, best)
        depth = _depth(defs, S)
        cons = {}
        for v, (_, a, b) in defs.items():
            for x in (a, b):
                if x in defs:
                    cons.setdefault(x, []).append(v)
        F = _cluster(defs, pos, cons, rng, rng.randint(kmin, kmax))
        plateau = rng.random() < plateau_p
        ts = time.process_time()
        new, nv, nz = solve_nbhd(p, defs, depth, F, rec, A, st["status"], solve_s, plateau, rng.randrange(1 << 30))
        st["t_solve"] += time.process_time() - ts
        st["iters"] += 1; st["model_vars"] += nv; st["model_z"] += nz
        if new is None:
            continue
        cand = realise(p, new, [pos])
        if cand is None:
            st["sched_fail"] += 1
            continue
        st["sched_ok"] += 1
        c = check_program(p, cand)
        if c < cost or (c == cost and plateau and cand != best):
            if c < cost:
                st["improved"] += 1
                if log: log(f"  iter {st['iters']} {cost}->{c} cpu {time.process_time()-t0:.0f}")
            else:
                st["plateau_acc"] += 1
            best, cost = cand, c
    st["cpu"] = time.process_time() - t0
    return best, cost, st
