import sys,time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.mitm_fast import FastMitmOracle
from santa.cheapest_next import tree_cost
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
for pid in sys.argv[1:]:
    p=ps[pid]; t0=time.time()
    S=set(p.starting_values)
    o=FastMitmOracle(S, p.value_limit, levels=3)
    tb=time.time()-t0
    res=[]
    for t in p.targets:
        r=o.plan(t, 40)
        res.append((r[0] if r else 99, t))
    res.sort()
    print(pid, 'build',round(tb,2),'tot',round(time.time()-t0,1),'sizes',o.sizes, 'best5',[c for c,_ in res[:5]])
