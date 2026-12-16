"""Backward demand-set regression (backward pulse over the set of still-needed values),
joined to a forward v2 program for the residual demand. Single process, small."""
import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission, Puzzle
from santa.verify import check_program
from santa.cheapest_next import solve as v2_solve

def bits(x): return x.bit_length()

def backward(p, theta_bits):
    starts = set(p.starting_values); limit = p.value_limit
    D = set(p.targets) - starts
    steps = []   # forward-order triples appended backward; reversed later: (v, op, a, b)
    def phi(x): return max(0, bits(x) - theta_bits)
    nsteps = 0
    while True:
        big = [d for d in D if bits(d) > theta_bits]
        if not big: break
        v = max(big)
        pool = sorted((D | starts) - {v})
        pool = [u for u in pool if u < v]
        ps = set(pool)
        best = None  # (score, cost, new_demands, triples)
        # 1. pure join: both operands already demanded/available
        for a in pool:
            if a * 2 > v: break
            if (v - a) in ps: best = (1e9, 1, [], [(v, "+", v - a, a)]); break
        if best is None:
            for a in pool:
                if a < 2 or a * a > v: continue
                if v % a == 0 and (v // a) in ps: best = (1e9, 1, [], [(v, "*", v // a, a)]); break
        if best is None:
            for u in pool:
                if u < 2: continue
                q, r = divmod(v, u)
                cands = []
                if r == 0:
                    cands.append((1, [q], [(v, "*", u, q)]))
                elif q == 1:
                    cands.append((1, [r], [(v, "+", u, r)]))
                else:
                    cands.append((2, [q, r], [(q * u, "*", u, q), (v, "+", q * u, r)]))
                s = u - r
                if r and (q + 1) * u <= limit:
                    cands.append((2, [q + 1, s], [((q + 1) * u, "*", u, q + 1), (v, "-", (q + 1) * u, s)]))
                for cost, new, tr in cands:
                    add = sum(phi(x) for x in set(new) if x not in ps)
                    # small non-available demands cost about 1-2 instructions later
                    extra = sum(1 for x in set(new) if x not in ps and phi(x) == 0)
                    gain = phi(v) - add
                    sc = gain / (cost + extra)
                    if best is None or sc > best[0]:
                        best = (sc, cost, new, tr)
        if best is None:      # nothing smaller available: leave v to the forward solver
            return None
        D.discard(v)
        for x in best[2]:
            if x not in starts: D.add(x)
        steps.append(best[3]); nsteps += best[1]
    fwd = []
    for tr in reversed(steps): fwd.extend(tr)
    return D, fwd

def to_triples(p, prog):
    regs = list(p.starting_values) + [None] * (48 - len(p.starting_values)); out = []
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        out.append((v, op, a, b)); regs[d] = v
    return out

def allocate(p, triples):
    """Linear-scan register allocation of a value-level program. Returns (program, peak live)."""
    starts = list(p.starting_values)
    # drop recomputations of values already defined (M1: values never forgotten)
    seen = set(starts); T = []
    for v, op, a, b in triples:
        if v in seen: continue
        assert a in seen and b in seen, (v, op, a, b)
        seen.add(v); T.append((v, op, a, b))
    last = {}
    for k, (v, op, a, b) in enumerate(T): last[a] = k; last[b] = k
    reg = {}; free = list(range(47, len(starts) - 1, -1)); peak = 0
    for i, s in enumerate(starts):
        if s not in reg: reg[s] = i
    prog = []
    for k, (v, op, a, b) in enumerate(T):
        ra, rb = reg[a], reg[b]
        for x in {a, b}:
            if last[x] == k: free.append(reg.pop(x))
        if not free: return None, 49
        d = free.pop(); reg[v] = d
        if v not in last: free.append(reg.pop(v))     # never read: target only
        prog.append((op, ra, rb, d)); peak = max(peak, len(reg))
    return prog, peak

def solve(p, theta_bits):
    r = backward(p, theta_bits)
    if r is None: return None
    D, fwd = r
    sub = Puzzle(p.id, p.starting_values, tuple(sorted(D)), p.value_limit)
    sp = v2_solve(sub, budget=300, score_budget=100) if D else []
    tri = to_triples(p, sp) + fwd
    prog, peak = allocate(p, tri)
    if prog is None: return ("regs", len(fwd), len(sp), peak)
    n = check_program(p, prog)
    return (n, len(fwd), len(sp), peak, len(D))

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
