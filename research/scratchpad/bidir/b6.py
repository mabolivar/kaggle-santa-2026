"""Register-feasible bidirectional scheme.
Backward pulse: state = demand set D (= values live at the cut); step = replace max(D) by its operands.
Resource: |D| <= CAP (register feasibility of the reversed program).
Join: when every demand is <= theta bits, the forward side (cheapest-next from the starts, demands pinned) covers D.
"""
import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa.solver import Machine, Planner
from santa.cheapest_next import tree_cost
from b2 import emit_plan

def bits(x): return x.bit_length()

def backward(p, theta_bits, cap, jq=0):
    starts = set(p.starting_values); limit = p.value_limit
    D = set(p.targets) - starts
    steps = []; maxD = len(D)
    def phi(x): return max(0, bits(x) - theta_bits)
    while True:
        big = [d for d in D if bits(d) > theta_bits]
        if not big: break
        v = max(big)
        pool = sorted(u for u in (D | starts) if u < v); ps = set(pool); best = None
        for a in pool:
            if a * 2 > v: break
            if (v - a) in ps: best = (1e9, [], [(v, "+", v - a, a)]); break
        if best is None:
            for a in pool:
                if a < 2 or a * a > v: continue
                if v % a == 0 and (v // a) in ps: best = (1e9, [], [(v, "*", v // a, a)]); break
        if best is None:
            room = cap - (len(D) - 1)          # v leaves D
            for u in pool:
                if u < 2: continue
                q, r = divmod(v, u); cands = []
                if r == 0: cands.append((1, [q], [(v, "*", u, q)]))
                elif q == 1: cands.append((1, [r], [(v, "+", u, r)]))
                else: cands.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
                if r and (q + 1) * u <= limit:
                    cands.append((2, [q + 1, u - r], [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, u - r)]))
                for cost, new, tr in cands:
                    fresh = [x for x in set(new) if x not in ps]
                    held = [x for x in fresh if not (jq and phi(x) == 0)]   # jq: small operands are rebuilt just in time
                    if len(held) > room: continue                  # resource (register) infeasible
                    add = sum(phi(x) for x in fresh)
                    extra = sum(1 for x in fresh if phi(x) == 0)
                    sc = (phi(v) - add) / (cost + extra)
                    if best is None or sc > best[0]: best = (sc, new, tr)
        if best is None: best = (0, [], [(v, "PLAN", 0, 0)])    # completion fallback: forward planner builds v
        D.discard(v)
        for x in best[1]:
            if x not in starts and not (jq and phi(x) == 0 and x not in D): D.add(x)
        maxD = max(maxD, len(D)); steps.append(best[2])
    fwd = []
    for tr in reversed(steps): fwd.extend(tr)
    return D, fwd, maxD

def solve(p, theta_bits, cap, jq=0, budget=300, score_budget=100):
    r = backward(p, theta_bits, cap, jq)
    if r is None: return ("nofeas",)
    D, fwd, maxD = r
    m = Machine(p); limit = p.value_limit
    if max(p.starting_values) < 2 and limit >= 2:
        one = p.starting_values[0]; m.emit("+", one, one, set())
    nuse = {}
    for v, op, a, b in fwd:
        if op == "PLAN": continue
        nuse[a] = nuse.get(a, 0) + 1; nuse[b] = nuse.get(b, 0) + 1
    def keep(): return {x for x, c in nuse.items() if c > 0 and x in m.where}
    # forward side: cheapest-next over the residual demand, demands pinned once built
    todo = {d for d in D if d not in m.where}
    while todo:
        pr = Planner(m.values, limit, budget=score_budget, beam=3); bt = None
        for t in sorted(todo):
            node = pr.plan(t); c = tree_cost(node)
            if bt is None or c < bt[0]: bt = (c, t, node)
            if c <= 1: break
        c, t, node = bt
        if c > 2:
            n2 = Planner(m.values, limit, budget=budget, beam=3).plan(t)
            if tree_cost(n2) < c: node = n2
        emit_plan(m, node, keep() | (D - todo)); todo.discard(t)
        todo = {d for d in todo if d not in m.where}
    nf = len(m.program)
    nplan = 0
    for v, op, a, b in fwd:
        if op == "PLAN":
            if v not in m.where:
                nplan += 1; emit_plan(m, Planner(m.values, limit, budget=budget, beam=3).plan(v), keep())
            continue
        for x in (a, b):
            if x not in m.where:      # just-in-time small operand (or an evicted one)
                emit_plan(m, Planner(m.values, limit, budget=budget, beam=3).plan(x), keep() | {a, b})
        m.emit(op, a, b, keep()); nuse[a] -= 1; nuse[b] -= 1
    while m.remaining:                      # safety net (should not happen)
        t = min(m.remaining); m.emit_tree(Planner(m.values, limit, budget=budget, beam=3).plan(t))
    n = check_program(p, m.program)
    return (n, len(m.program) - nf, nf, len(D), maxD, nplan)

if __name__ == "__main__":
    ids = sys.argv[1].split(","); thetas = [int(x) for x in sys.argv[2].split(",")]; caps = [int(x) for x in sys.argv[3].split(",")]
    P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
    v4 = load_submission("/home/user/kaggle-santa-2026/submissions/v4.csv")
    v2 = load_submission("/home/user/kaggle-santa-2026/submissions/v2.csv")
    for i in ids:
        p = P[i]; t0 = time.time(); res = {}
        for th in thetas:
            for cap in caps:
              for jq in (0, 1):
                try: res[f"{th}/{cap}/{jq}"] = solve(p, th, cap, jq)
                except Exception as e: res[f"{th}/{cap}/{jq}"] = ("err", repr(e)[:60])
        ok = [(r[0], k) for k, r in res.items() if isinstance(r[0], int)]
        print(json.dumps(dict(id=i, k=len(p.starting_values), maxstart=max(p.starting_values), n=len(set(p.targets) - set(p.starting_values)),
              limbits=bits(p.value_limit), v2=len(v2[i]), v4=len(v4[i]), best=min(ok) if ok else None, res=res, sec=round(time.time() - t0, 1))), flush=True)
