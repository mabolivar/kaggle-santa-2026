"""b1 + just-in-time forward replay on Machine (pinned demands), so that 48 registers hold."""
import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa.solver import Machine, Planner
from b1 import backward, bits

def emit_plan(m, node, keep):
    uses = {}; seen = set()
    def count(n):
        if isinstance(n, int) or n[3] in seen: return
        seen.add(n[3])
        for c in (n[1], n[2]):
            cv = c if isinstance(c, int) else c[3]
            uses[cv] = uses.get(cv, 0) + 1; count(c)
    count(node)
    pinned = {v for v in uses if v in m.where} | {v for v in keep if v in m.where}
    return m._emit(node, pinned, uses)

def solve(p, theta_bits, budget=300):
    r = backward(p, theta_bits)
    if r is None: return None
    D, fwd = r
    m = Machine(p); limit = p.value_limit
    if max(p.starting_values) < 2 and limit >= 2:
        one = p.starting_values[0]; m.emit("+", one, one, set())
    nuse = {}
    for v, op, a, b in fwd:
        nuse[a] = nuse.get(a, 0) + 1; nuse[b] = nuse.get(b, 0) + 1
    built = 0
    for v, op, a, b in fwd:
        keep = {x for x, c in nuse.items() if c > 0}
        for x in (a, b):
            if x not in m.where:
                node = Planner(m.values, limit, budget=budget, beam=3).plan(x)
                n0 = len(m.program); emit_plan(m, node, keep); built += len(m.program) - n0
        assert a in m.where and b in m.where
        m.emit(op, a, b, keep)
        nuse[a] -= 1; nuse[b] -= 1
    # leftover small targets (never used as operands)
    while m.remaining:
        t = min(m.remaining)
        node = Planner(m.values, limit, budget=budget, beam=3).plan(t)
        n0 = len(m.program); m.emit_tree(node); built += len(m.program) - n0
    n = check_program(p, m.program)
    return (n, len(fwd), built, len(D))

if __name__ == "__main__":
    ids = sys.argv[1].split(","); thetas = [int(x) for x in sys.argv[2].split(",")]
    P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
    v4 = load_submission("/home/user/kaggle-santa-2026/submissions/v4.csv")
    v2 = load_submission("/home/user/kaggle-santa-2026/submissions/v2.csv")
    for i in ids:
        p = P[i]; t0 = time.time(); res = {}
        for th in thetas:
            try: res[th] = solve(p, th)
            except Exception as e: res[th] = ("err", repr(e)[:80])
        ok = [(r[0], th) for th, r in res.items() if r and isinstance(r[0], int)]
        print(json.dumps(dict(id=i, k=len(p.starting_values), maxstart=max(p.starting_values), n=len(set(p.targets) - set(p.starting_values)),
              limbits=bits(p.value_limit), v2=len(v2[i]), v4=len(v4[i]), best=min(ok) if ok else None, res=res, sec=round(time.time() - t0, 1))), flush=True)
