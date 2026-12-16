"""Basis / marginal decomposition of programs (report/direction_review.md, step 1).

    python scripts/decompose.py out.json ids.json name=path.csv|path.progs.json[:suffix] ...

Per program: replay to a value DAG (first recipe per distinct value), then
  shared   = values needed by >= 2 targets' closures (or by a target that is itself an operand)
  pc(t)    = private cone: values that become dead when target t is no longer required
  m3(t)    = exact cheapest re-derivation of t (<= 3 new values, else '4+') from W = all values minus pc(t)
  reach    = helpers by number of nearest downstream targets (paths stop at targets): 1 / 2-4 / >= 5
  curve    = instruction index of each successive first target appearance
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.verify import check_program  # noqa: E402


def lift(p, prog):
    """value -> (op, a, b) first recipe; order of creation; first-target curve."""
    regs = dict(enumerate(p.starting_values))
    rec, order = {}, []
    S = set(p.starting_values)
    T = set(p.targets) - S
    seen_t, curve = set(), []
    for k, (op, i, j, d) in enumerate(prog):
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        if v not in S and v not in rec:
            rec[v] = (op, a, b)
            order.append(v)
        if v in T and v not in seen_t:
            seen_t.add(v)
            curve.append(k + 1)
    return rec, order, S, T, curve


def closure(rec, S, roots):
    need, st = set(), list(roots)
    while st:
        v = st.pop()
        if v in need or v in S:
            continue
        need.add(v)
        st += rec[v][1:]
    return need


def one_op(W, L):
    """All one-op results over the value array W (sorted unique int64), within [1, L]."""
    a = W[:, None]
    b = W[None, :]
    out = [(a + b).ravel(), (a - b).ravel()]
    ok = a.astype(np.float64) * b.astype(np.float64) <= L * 1.0000001
    out.append(np.where(ok, a * np.where(ok, b, 1), 0).ravel())
    out.append(np.where(a % b == 0, a // b, 0).ravel())
    x = np.unique(np.concatenate(out))
    return x[(x > 0) & (x <= L)]


def inv(t, W, L):
    """All x with x o c == t or c o x == t for some c in W (t: int64 array). Returns flat array."""
    t = t[:, None]
    c = W[None, :]
    out = [(t - c).ravel(), (t + c).ravel(), (c - t).ravel()]
    out.append(np.where(t % c == 0, t // c, 0).ravel())                       # x * c = t
    ok = t.astype(np.float64) * c.astype(np.float64) <= L * 1.0000001
    out.append(np.where(ok, t * np.where(ok, c, 1), 0).ravel())               # x / c = t
    out.append(np.where(c % t == 0, c // t, 0).ravel())                       # c / x = t
    t1 = t.ravel()
    out.append(np.where(t1 % 2 == 0, t1 // 2, 0))                             # x + x = t
    rt = np.sqrt(t1.astype(np.float64)).astype(np.int64)
    for d in (-1, 0, 1):                                                      # x * x = t
        out.append(np.where((rt + d) * (rt + d) == t1, rt + d, 0))
    x = np.concatenate(out)
    x = x[(x > 0) & (x <= L)]
    return np.unique(x)


def isin(x, P):
    i = np.searchsorted(P, x)
    i[i == len(P)] = 0
    return P[i] == x


def marginal(t, Wset, L):
    """Exact min number of new values (1, 2, 3, else 4) to get t from the value set W."""
    W = np.array(sorted(Wset), dtype=np.int64)
    if t in Wset:
        return 0
    P1 = one_op(W, L)
    ta = np.array([t], dtype=np.int64)
    if isin(ta, P1)[0]:
        return 1
    X1 = inv(ta, W, L)                       # t = x o c
    if isin(X1, P1).any():
        return 2
    # 3 values: chain t = (y o c) o c'  with y in P1, or t = x o x' with x, x' in P1, or t = x o x (x 2-op)
    X2 = inv(X1, W, L)
    if isin(X2, P1).any():
        return 3
    f = P1.astype(np.float64)
    for cand in (t - P1, P1 - t, P1 + t):
        cand = cand[cand > 0]
        if isin(cand, P1).any():
            return 3
    d = P1[(P1 > 1) & (t % np.maximum(P1, 1) == 0)]
    if len(d) and isin(t // d, P1).any():
        return 3
    ok = f * t <= L
    if ok.any() and isin(P1[ok] * t, P1).any():
        return 3
    # t = y o x (either order) with x in P1 and y built from x: y = x o c (c in W) or y = x o x
    x = P1
    ys = [t - x, t + x, x - t, np.where(t % x == 0, t // x, 0), np.where(ok, np.where(ok, x, 1) * t, 0),
          np.where(x % t == 0, x // t, 0)]
    for y in ys:
        k = y > 0
        y, xx = y[k], x[k]
        if not len(y):
            continue
        fy = y.astype(np.float64) * xx.astype(np.float64)
        rel = [y - xx, xx - y, y + xx, np.where(y % xx == 0, y // xx, 0), np.where(xx % y == 0, xx // y, 0),
               np.where(fy <= L, y * np.where(fy <= L, xx, 1), 0)]
        if any(isin(r, W).any() for r in rel):
            return 3
        fx = xx.astype(np.float64)
        if ((y == 2 * xx) | ((fx * fx <= L) & (y == xx * np.where(fx * fx <= L, xx, 1)))).any():
            return 3
    return 4


def analyse(p, prog, deep=True):
    check_program(p, prog)
    rec, order, S, T, curve = lift(p, prog)
    L = p.value_limit
    full = closure(rec, S, T)
    cons = {v: set() for v in full}
    for v in full:
        for u in set(rec[v][1:]):
            if u in cons:
                cons[u].add(v)
    helpers = [v for v in full if v not in T]
    # nearest downstream targets
    memo = {}

    def near(v):
        if v in memo:
            return memo[v]
        s = set()
        for c in cons[v]:
            s |= {c} if c in T else near(c)
        memo[v] = s
        return s

    sys.setrecursionlimit(10000)
    reach = [len(near(h)) for h in helpers]
    r = dict(n=len(prog), values=len(full), dead=len(rec) - len(full), targets=len(T), helpers=len(helpers),
             reach1=sum(x == 1 for x in reach), reach2_4=sum(2 <= x <= 4 for x in reach),
             reach5=sum(x >= 5 for x in reach),
             cons1=sum(len(cons[h]) == 1 for h in helpers),
             t_operand=sum(1 for t in T if cons[t]), curve=curve)
    pcs, ms, pc_t = [], [], {}
    for t in sorted(T):
        rest = closure(rec, S, T - {t})
        pc = len(full) - len(rest)
        pcs.append(pc)
        if deep and pc >= 1:
            W = rest | S
            ms.append(min(pc, marginal(t, W, L)))
        else:
            ms.append(pc)
    r.update(pc=pcs, m=ms, pc_sum=sum(pcs), m_sum=sum(ms), shared=len(full) - sum(pcs))
    return r


def main():
    out, ids = sys.argv[1], json.load(open(sys.argv[2]))
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    res = {}
    for spec in sys.argv[3:]:
        name, path = spec.split("=")
        suf = ""
        if ":" in path:
            path, suf = path.split(":")
        progs = load_submission(path) if path.endswith(".csv") else json.load(open(path))
        res[name] = {}
        for pid in ids:
            res[name][pid] = analyse(P[pid], [tuple(i) for i in progs[pid + suf]])
            r = res[name][pid]
            print(name, pid, r["n"], r["values"], "shared", r["shared"], "pc", r["pc_sum"], "m", r["m_sum"],
                  "first", r["curve"][0], flush=True)
        json.dump(res, open(out, "w"))


if __name__ == "__main__":
    main()
