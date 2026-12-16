"""Value-set cut-and-regrow LNS with plateau acceptance (proof of concept).

Idea borrowed from the public Santa 2026 notebooks (see report/public_notebooks.md,
"value-set LNS"); the implementation is ours and reuses the definition table of
`path_relinking` (lift / closure / realise).

State: defs[v] = (op, a, b) for every value the program needs. One move:

  1. CUT    pick 1-2 random values and their *private cone* (operands whose
            users are all inside the cut), up to a random size cap.
  2. REGROW every value that lost an operand, and every cut target, is
            re-derived from the pool = all remaining values that do not depend
            on it, exactly, with at most 0..3 new values:
              0 new:  u = a op b            a, b in pool
              1 new:  u = x op d            x in P1 = pool (op) pool
              2 new:  u = x op d, x = y op d',  y in P1        (chain)
                      u = x op y            x, y in P1         (meet in the middle)
            P1 is a sorted numpy table of all pair results, so each case is a
            vectorised searchsorted.
  3. ACCEPT if the garbage-collected program is not longer (plateau walk), or,
            with a small probability, up to `slack` longer; only programs that
            `realise` schedules into the real register file are accepted.

`improve(puzzle, program, time_limit)` returns a verified program that is never
longer than the input.
"""
from __future__ import annotations

import random
import time

import numpy as np

from santa.io import Program, Puzzle
from santa.path_relinking import closure, lift, realise
from santa.verify import check_program

_OPC = "+-*/"


def pair_table(A: np.ndarray, lim: int):
    """All a op b (a, b in A) as sorted unique (vals, op, left, right); val = left op right."""
    i, j = np.triu_indices(len(A))
    x, y = A[i], A[j]                       # x <= y (A sorted)
    vs, os_, ls, rs = [], [], [], []
    m = x <= lim - y
    vs.append(x[m] + y[m]); os_.append(np.zeros(m.sum(), np.int8)); ls.append(x[m]); rs.append(y[m])
    m = y > x
    vs.append(y[m] - x[m]); os_.append(np.ones(m.sum(), np.int8)); ls.append(y[m]); rs.append(x[m])
    m = (x > 1) & (x <= lim // y)
    vs.append(x[m] * y[m]); os_.append(np.full(m.sum(), 2, np.int8)); ls.append(x[m]); rs.append(y[m])
    m = (x > 1) & (y > x) & (y % x == 0)
    vs.append(y[m] // x[m]); os_.append(np.full(m.sum(), 3, np.int8)); ls.append(y[m]); rs.append(x[m])
    v = np.concatenate(vs); o = np.concatenate(os_); l = np.concatenate(ls); r = np.concatenate(rs)
    v, idx = np.unique(v, return_index=True)
    return v, o[idx], l[idx], r[idx]


def _find(sorted_arr, q):
    """Indices into sorted_arr for each q, and the hit mask."""
    k = np.searchsorted(sorted_arr, q)
    k[k >= len(sorted_arr)] = 0
    return k, sorted_arr[k] == q


def _forms(u: int, D: np.ndarray, lim: int):
    """Partners x with u = f(x, d), d in D. Returns (x, kind, d); kind indexes _RECIPE."""
    xs, ks, ds = [], [], []

    def add(x, kind, d):
        xs.append(x); ks.append(np.full(len(x), kind, np.int8)); ds.append(d)

    m = D < u
    add(u - D[m], 0, D[m])                               # u = x + d
    m = D <= lim - u
    add(u + D[m], 1, D[m])                               # u = x - d
    m = D > u
    add(D[m] - u, 2, D[m])                               # u = d - x
    m = (D > 1) & (D < u) & (u % D == 0)
    add(u // D[m], 3, D[m])                              # u = x * d
    m = (D > 1) & (D <= lim // u)
    add(u * D[m], 4, D[m])                               # u = x / d
    m = (D > u) & (D % u == 0)
    add(D[m] // u, 5, D[m])                              # u = d / x
    return np.concatenate(xs), np.concatenate(ks), np.concatenate(ds)


def _recipe(kind, x, d):
    x, d = int(x), int(d)
    return (("+", x, d), ("-", x, d), ("-", d, x), ("*", x, d), ("/", x, d), ("/", d, x))[kind]


def regrow(u: int, pool: set, lim: int, budget: int, rng, cache: dict):
    """New definitions [(value, (op, a, b)), ...] ending with u, using <= budget new values, or None."""
    A = cache.get("A")
    if A is None:
        A = cache["A"] = np.array(sorted(pool), dtype=np.int64)
    x, k, d = _forms(u, A, lim)
    idx, hit = _find(A, x)
    h = np.flatnonzero(hit)
    if len(h):
        c = h[rng.randrange(len(h))]
        return [(u, _recipe(k[c], x[c], d[c]))]
    if budget < 1:
        return None
    P = cache.get("P")
    if P is None:
        P = cache["P"] = pair_table(A, lim)
    pv, po, pl, pr = P

    def pdef(i):
        return int(pv[i]), (_OPC[po[i]], int(pl[i]), int(pr[i]))

    idx, hit = _find(pv, x)
    h = np.flatnonzero(hit)
    if len(h):                                           # 1 new value
        c = h[rng.randrange(len(h))]
        return [pdef(idx[c]), (u, _recipe(k[c], x[c], d[c]))]
    if budget < 2:
        return None
    # 2 new values, meet in the middle: u = p op q with p, q in P1
    xs, ks, ds = _forms(u, pv, lim)
    idx, hit = _find(pv, xs)
    h = np.flatnonzero(hit)
    if len(h):
        c = h[rng.randrange(len(h))]
        j, _ = _find(pv, ds[c:c + 1])
        out = [pdef(idx[c])]
        if int(xs[c]) != int(ds[c]):
            out.append(pdef(j[0]))
        return out + [(u, _recipe(ks[c], xs[c], ds[c]))]
    # 2 new values, chain: u = x op d, x = y op d', y in P1
    cand = np.flatnonzero((x > 0) & (x <= lim))
    for c in rng.sample(list(cand), min(len(cand), 64)):
        xv = int(x[c])
        y, ky, dy = _forms(xv, A, lim)
        idx, hit = _find(pv, y)
        h = np.flatnonzero(hit)
        if len(h):
            e = h[rng.randrange(len(h))]
            return [pdef(idx[e]), (xv, _recipe(ky[e], y[e], dy[e])), (u, _recipe(k[c], x[c], d[c]))]
    if budget < 3:
        return None
    # 3 new values: u = w op d, w = p op q with p, q in P1 (a few random w only)
    for c in rng.sample(list(cand), min(len(cand), 12)):
        w = int(x[c])
        xs, ks, ds = _forms(w, pv, lim)
        idx, hit = _find(pv, xs)
        h = np.flatnonzero(hit)
        if len(h):
            e = h[rng.randrange(len(h))]
            j, _ = _find(pv, ds[e:e + 1])
            out = [pdef(idx[e])]
            if int(xs[e]) != int(ds[e]):
                out.append(pdef(j[0]))
            return out + [(w, _recipe(ks[e], xs[e], ds[e])), (u, _recipe(k[c], x[c], d[c]))]
    return None


def improve(puzzle: Puzzle, program: Program, time_limit: float = 30.0, seed: int = 1,
            slack: int = 2, p_up: float = 0.02, reset: int = 400, stats: dict | None = None) -> Program:
    rng = random.Random(seed)
    t_end = time.time() + time_limit
    starts = set(puzzle.starting_values)
    lim = puzzle.value_limit
    roots = [t for t in puzzle.targets if t not in starts]
    T = set(roots)
    defs, pos = lift(puzzle, program)
    order = closure(defs, roots, starts, pos)
    cur = {v: defs[v] for v in order}
    best_prog, best_defs, best_pos = list(program), dict(cur), dict(pos)
    st = stats if stats is not None else {}
    st.update(moves=0, repaired=0, accepted=0, side=0, gains=0, unsched=0)
    last_imp = 0
    while time.time() < t_end and len(cur) > len(roots):
        st["moves"] += 1
        if st["moves"] - last_imp > reset and len(cur) > len(best_defs):
            cur, pos, last_imp = dict(best_defs), dict(best_pos), st["moves"]
        users: dict[int, set] = {}
        for v, (_, a, b) in cur.items():
            users.setdefault(a, set()).add(v)
            users.setdefault(b, set()).add(v)
        # --- cut: random roots + private cone -----------------------------------
        keys = list(cur)
        R = set(rng.sample(keys, 2 if rng.random() < 0.3 and len(keys) > 2 else 1))
        cap = rng.randint(8, 24) if rng.random() < 0.125 else rng.randint(3, 10)
        grew = True
        while grew and len(R) < cap:
            grew = False
            for v in list(R):
                for p in cur[v][1:]:
                    if p in starts or p in R or len(R) >= cap:
                        continue
                    if users[p] <= R:
                        R.add(p)
                        grew = True
        n_t = sum(1 for v in R if v in T)
        budget = (len(R) - n_t) - 1 + (1 if rng.random() < 0.5 else 0)
        if rng.random() < 0.25:
            budget += rng.randint(1, slack)
        if budget < 0:
            continue
        # --- regrow -------------------------------------------------------------
        nd = {v: d for v, d in cur.items() if v not in R}
        broken = [v for v, (_, a, b) in nd.items() if a in R or b in R] + [v for v in R if v in T]
        broken.sort(key=lambda v: pos.get(v, 1 << 30))
        pending = set(broken)
        for v in broken:
            nd.pop(v, None)
        n_new, ok = 0, True
        for u in broken:
            dep, stack = {u}, [u]                        # values that (transitively) use u
            while stack:
                y = stack.pop()
                for z in users.get(y, ()):
                    if z not in dep and z in nd:
                        dep.add(z)
                        stack.append(z)
            pool = (starts | nd.keys()) - dep - pending
            new = regrow(u, pool, lim, min(3, budget - n_new), rng, {})
            if new is None:
                ok = False
                break
            for v, d in new:
                if v not in nd and v not in starts:
                    nd[v] = d
                    if v != u:
                        n_new += 1
                    users.setdefault(d[1], set()).add(v)
                    users.setdefault(d[2], set()).add(v)
            pending.discard(u)
        if not ok:
            continue
        st["repaired"] += 1
        order = closure(nd, roots, starts)
        if order is None:
            continue
        cost = len(order)
        if cost > len(best_defs) + slack or (cost > len(cur) and rng.random() > p_up):
            continue
        nd = {v: nd[v] for v in order}
        prog = realise(puzzle, nd, [pos])
        if prog is None:
            st["unsched"] += 1
            continue
        st["accepted"] += 1
        if cost == len(cur):
            st["side"] += 1
        cur = nd
        _, pos = lift(puzzle, prog)
        if cost < len(best_defs):
            st["gains"] += len(best_defs) - cost
            best_prog, best_defs, best_pos, last_imp = prog, dict(nd), dict(pos), st["moves"]
    check_program(puzzle, best_prog)
    return best_prog
