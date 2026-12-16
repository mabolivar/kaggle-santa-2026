import sys, time
sys.path.insert(0, "src")
import santa.p4_hub_share as P
from santa.io import load_puzzles
orig = P._hub_search
log = []
def hs(rem, price, S, pl, tab, limit, **kw):
    # replicate with verbose
    import numpy as np
    S_arr = np.array(sorted(S), dtype=np.int64); P_arr = np.array(sorted(pl.P), dtype=np.int64)
    cands = P._screen(rem, price, S_arr, P_arr, limit, S, pl.P)
    rows = []
    for u, sc in cands:
        q = P._planner_plus(pl, u, limit)
        gross = 0; deps = []
        for t in rem:
            s = 1 if t in q.P else (2 if q.two_step(t) is not None else None)
            if s is not None and price[t] > s: gross += price[t]-s; deps.append((t, price[t], s))
        c, node = tab.cost(u)
        if node is None: c = P.tree_cost(pl.plan(u))
        rows.append((gross - c, gross, c, sc, u, deps))
    rows.sort(key=lambda r: -r[0])
    print(len(S), "prices", sorted(price.values())[:8], "top:", [(r[0], r[1], r[2], r[3], len(r[5])) for r in rows[:5]])
    return orig(rem, price, S, pl, tab, limit, **kw)
P._hub_search = hs
ps = load_puzzles("data/practice_puzzles.csv")[::4]
for pid in sys.argv[1:]:
    p = [q for q in ps if q.id == pid][0]
    st = {}; P.solve(p, stats=st, time_limit=30); print(pid, st)
