"""b1 backward + v2 for the residual demand, then DFS re-ordering of the value-level DAG
(build each value just before its first use) and linear-scan allocation. Reports M1 length and peak liveness."""
import sys, time, json
sys.setrecursionlimit(20000)
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission, Puzzle
from santa.verify import check_program
from santa.cheapest_next import solve as v2_solve
from b1 import to_triples, allocate, bits
from b3 import backward
from peak import peak_live

def solve(p, th, W):
    defs_b = backward(p, th, W)
    starts = set(p.starting_values)
    need = set()
    for v, (_, op, a, b) in defs_b.items():
        for x in (a, b):
            if x not in defs_b and x not in starts: need.add(x)
    need |= {t for t in p.targets if t not in defs_b and t not in starts}
    sub = Puzzle(p.id, p.starting_values, tuple(sorted(need)), p.value_limit)
    sp = v2_solve(sub, budget=300, score_budget=100) if need else []
    defs = {}
    for v, op, a, b in to_triples(p, sp): defs.setdefault(v, (op, a, b))
    for v, (_, op, a, b) in defs_b.items(): defs.setdefault(v, (op, a, b))
    size = {}
    def sz(v):
        if v in starts or v not in defs: return 0
        if v in size: return size[v]
        size[v] = 0
        size[v] = 1 + sz(defs[v][1]) + sz(defs[v][2]); return size[v]
    best = None
    for mode in ("asc", "desc", "big-first", "small-first"):
        order = []; seen = set(starts)
        def visit(v):
            if v in seen: return
            seen.add(v); op, a, b = defs[v]
            xs = sorted((a, b), key=sz, reverse=(mode != "small-first"))
            for x in xs: visit(x)
            order.append((v, op, a, b))
        ts = sorted(set(p.targets) - starts, reverse=(mode == "desc"))
        for t in ts: visit(t)
        prog, peak = allocate(p, order)
        if prog is not None:
            n = check_program(p, prog)
            if best is None or n < best[0]: best = (n, peak, mode)
        else:
            pk = peak_live(p, order)
            if best is None or (best[0] == 'regs' and pk[0] < best[3]): best = ('regs', len(order), mode, pk[0])
    return best + (len(defs_b), len(sp))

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
        m1 = [(r[1], k) for k, r in res.items() if r[0] == "regs"]
        print(json.dumps(dict(id=i, k=len(p.starting_values), maxstart=max(p.starting_values), n=len(set(p.targets) - set(p.starting_values)),
              limbits=bits(p.value_limit), v2=len(v2[i]), v4=len(v4[i]), best=min(ok) if ok else None, best_m1_infeasible=min(m1) if m1 else None, res=res, sec=round(time.time() - t0, 1))), flush=True)
