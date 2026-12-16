"""Harvest decision instances with exact short-horizon labels.

Instance = (S, n): Planner search node n at a realistic mid-run register set S.
Actions  = the Planner's first-step candidates for n (add/sub/mul/mulsub/dbl/inc with radix a).
Label    = const + sum of exact BudgetTable(K=3) costs of the candidate's residual children
           (children with cost > 3 get the admissible lower bound 4 and the label is marked inexact).
Usage: python label.py <slice_offset> <time_cap_s> <out.pkl>
"""
import sys, time, math, pickle, random
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.pair_oracle import learned_v2, FastPlanner, CostModel, DEFAULT_W, features
from santa.solver import Planner
from santa.p3_backward_budget import BudgetTable

off, cap, out = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
PZ = [p for p in load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[off::4]
      if p.family != 'tiny']
rng = random.Random(off)
model = CostModel(DEFAULT_W)


def states(p, prog, fracs=(0.35, 0.7)):
    regs = [None] * p.registers
    for k, v in enumerate(p.starting_values):
        regs[k] = v
    cov = set(p.starting_values)
    want = {max(1, int(f * len(prog))) for f in fracs}
    res = []
    for i, (op, a, b, d) in enumerate(prog, 1):
        x, y = regs[a], regs[b]
        regs[d] = x + y if op == '+' else x - y if op == '-' else x * y if op == '*' else x // y
        cov.add(regs[d])
        if i in want:
            S = {v for v in regs if v is not None}
            rem = sorted(set(p.targets) - cov)
            if rem:
                res.append((S, rem))
    return res


def cands(pl, n):
    S, P, L = pl.S, pl.P, pl.limit
    out = []
    for a in pl.Sl:
        if a < n:
            d = n - a
            if d <= n // 2 or d in S or d in P:
                out.append(('add', a, [d], 1))
            if a >= 2:
                q, r = divmod(n, a)
                if q >= 2:
                    out.append(('mulr' if r else 'mul0', a, [q, r] if r else [q], 2 if r else 1))
                    if r and a * (q + 1) <= L:
                        out.append(('mulsub', a, [q + 1, a - r], 2))
        elif a > n:
            d = a - n
            if d <= n // 2 or d in S or d in P:
                out.append(('sub', a, [d], 1))
    if n % 2 == 0:
        out.append(('dbl', None, [n // 2], 1))
    elif n > 1:
        out.append(('inc', None, [n - 1, 1], 1))
    return out


rows = []
t0 = time.time()
nlab = 0
for p in PZ:
    if time.time() - t0 > cap:
        break
    prog = learned_v2(p)
    for S, rem in states(p, prog):
        if time.time() - t0 > cap:
            break
        L = p.value_limit
        hp = Planner(S, L, budget=1)                      # original h
        lp = FastPlanner(S, L, budget=300, beam=3, model=model)
        bt = BudgetTable(S, L, K=3, planner=hp)
        for t in rng.sample(rem, min(2, len(rem))):
            lp.memo = {}
            lp.budget = 300
            lp.plan(t)
            nodes = [n for n in lp.memo if n not in S and n not in hp.P]
            rng.shuffle(nodes)
            for n in nodes[:6]:
                if time.time() - t0 > cap:
                    break
                if hp.two_step(n) is not None:
                    continue                              # exact 2-step: no ranking needed
                C = cands(hp, n)
                if len(C) < 3:
                    continue
                lab, exact = [], []
                for kind, a, ch, c0 in C:
                    tot, ex = c0, True
                    for c in ch:
                        k, _ = bt.cost(c)
                        if k is None:
                            k, ex = 4, False
                        tot += k
                    lab.append(tot)
                    exact.append(ex)
                    nlab += len(ch)
                rows.append(dict(pid=p.id, fam=p.family, n=n, t=t, Sl=sorted(S), L=L,
                                 C=[(k, a, ch, c0) for k, a, ch, c0 in C], y=lab, ex=exact))
    print(p.id, len(rows), f'{time.time()-t0:.0f}s', flush=True)
el = time.time() - t0
pickle.dump(dict(rows=rows, secs=el, child_queries=nlab), open(out, 'wb'))
print('instances', len(rows), 'cands', sum(len(r['C']) for r in rows), 'child queries', nlab, f'{el:.0f}s')
