import sys,time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Planner
from santa.cheapest_next import tree_cost
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
for pid in sys.argv[1:]:
    p=ps[pid]; t0=time.time()
    S=set(p.starting_values)
    pl=Planner(S, p.value_limit, budget=3000, beam=3)
    res=sorted((tree_cost(pl.plan(t)),t) for t in p.targets)
    print(pid, round(time.time()-t0,1), [c for c,_ in res[:6]])
