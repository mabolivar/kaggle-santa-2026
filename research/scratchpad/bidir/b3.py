"""Backward demand-set pulse (greedy, potential-guided) + DFS just-in-time forward replay.
W = window: operand u is taken from the W largest demands below v (register/liveness control)."""
import sys, time, json
sys.setrecursionlimit(10000)
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa.solver import Machine, Planner
from b2 import emit_plan

def bits(x): return x.bit_length()

def backward(p, theta_bits, W):
    starts = set(p.starting_values); limit = p.value_limit
    D = set(p.targets) - starts
    defs = {}
    def phi(x): return max(0, bits(x) - theta_bits)
    while True:
        big = [d for d in D if bits(d) > theta_bits and d not in defs]
        if not big: break
        v = max(big)
        allp = sorted(u for u in (D | starts) if u < v)
        pool = sorted(set(allp[-W:]) | {s for s in starts if s < v}) if W else allp
        ps = set(pool); best = None
        for a in pool:
            if a * 2 > v: break
            if (v - a) in ps: best = (1e9, [], [(v, "+", v - a, a)]); break
        if best is None:
            for a in pool:
                if a < 2 or a * a > v: continue
                if v % a == 0 and (v // a) in ps: best = (1e9, [], [(v, "*", v // a, a)]); break
        if best is None:
            for u in pool:
                if u < 2: continue
                q, r = divmod(v, u); cands = []
                if r == 0: cands.append((1, [q], [(v, "*", u, q)]))
                elif q == 1: cands.append((1, [r], [(v, "+", u, r)]))
                else: cands.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
                if r and (q + 1) * u <= limit:
                    cands.append((2, [q + 1, u - r], [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, u - r)]))
                for cost, new, tr in cands:
                    fresh = [x for x in set(new) if x not in D and x not in starts]
                    add = sum(phi(x) for x in fresh)
                    extra = sum(1 for x in fresh if phi(x) == 0)
                    sc = (phi(v) - add) / (cost + extra)
                    if best is None or sc > best[0]: best = (sc, new, tr)
        if best is None: break
        for x in best[1]:
            if x not in starts: D.add(x)
        for tr in best[2]: defs.setdefault(tr[0], tr)
        if v not in defs: break
    return defs

def solve(p, theta_bits, W, budget=300):
    defs = backward(p, theta_bits, W)
    m = Machine(p); limit = p.value_limit
    if max(p.starting_values) < 2 and limit >= 2:
        one = p.starting_values[0]; m.emit("+", one, one, set())
    nuse = {}
    for v, (_, op, a, b) in defs.items():
        nuse[a] = nuse.get(a, 0) + 1; nuse[b] = nuse.get(b, 0) + 1
    stat = dict(back=0, fwd=0)
    done = set(m.where)
    def keep(): return {x for x, c in nuse.items() if c > 0 and x in m.where}
    def build(v):
        if v in m.where: return
        if v in defs and v not in done:
            _, op, a, b = defs[v]
            # build the larger operand first; the small one just in time
            for x in sorted((a, b), reverse=True): build(x)
            for x in (a, b):                      # may have been evicted meanwhile?
                assert x in m.where, "operand lost"
            n0 = len(m.program); m.emit(op, a, b, keep()); stat["back"] += len(m.program) - n0
            nuse[a] -= 1; nuse[b] -= 1; done.add(v)
        else:
            node = Planner(m.values, limit, budget=budget, beam=3).plan(v)
            n0 = len(m.program); emit_plan(m, node, keep()); stat["fwd"] += len(m.program) - n0
    for t in sorted(set(p.targets) - set(p.starting_values)): 
        if t in m.remaining: build(t)
    assert not m.remaining
    n = check_program(p, m.program)
    return (n, stat["back"], stat["fwd"])

if __name__ == "__main__":
    ids = sys.argv[1].split(","); thetas = [int(x) for x in sys.argv[2].split(",")]; Ws = [int(x) for x in sys.argv[3].split(",")]
    P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
    v4 = load_submission("/home/user/kaggle-santa-2026/submissions/v4.csv")
    v2 = load_submission("/home/user/kaggle-santa-2026/submissions/v2.csv")
    for i in ids:
        p = P[i]; t0 = time.time(); res = {}
        for th in thetas:
            for W in Ws:
                try: res[f"{th}/{W}"] = solve(p, th, W)
                except Exception as e: res[f"{th}/{W}"] = ("err", repr(e)[:60])
        ok = [(r[0], k) for k, r in res.items() if isinstance(r[0], int)]
        print(json.dumps(dict(id=i, k=len(p.starting_values), maxstart=max(p.starting_values), n=len(set(p.targets) - set(p.starting_values)),
              limbits=bits(p.value_limit), v2=len(v2[i]), v4=len(v4[i]), best=min(ok) if ok else None, res=res, sec=round(time.time() - t0, 1))), flush=True)
