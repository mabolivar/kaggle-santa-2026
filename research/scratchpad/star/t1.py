import sys, time, numpy as np, math, resource
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import tree_cost
from santa.star_match import StarMatcher
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
kw=eval(sys.argv[1]) if len(sys.argv)>1 else {}
for idx in (4,7,17,1):
    p=P[idx]; m=Machine(p); L=p.value_limit
    while m.remaining and len(m.values)<40:
        pl=Planner(m.values,L,budget=300)
        best=min(((tree_cost(n),t,n) for t in sorted(m.remaining) for n in [pl.plan(t)]),key=lambda z:z[:2])
        m.emit_tree(best[2])
    pl=Planner(m.values,L,budget=300)
    rem=sorted(m.remaining); pc={t:tree_cost(pl.plan(t)) for t in rem}
    for rep in range(2 if idx==4 else 1):
        t0=time.time(); sm=StarMatcher(m.values,L,**kw); tb=time.time()-t0
        r=sm.match_all(rem, collect_hubs=True); tm=time.time()-t0
    print(p.id,p.family,L.bit_length(),'sizes',sm.sizes,'build',round(tb,2),'total',round(tm,2),{k:(round(v,2) if isinstance(v,float) else v) for k,v in sm.stats.items()})
    print('  planner',[pc[t] for t in rem],sum(pc.values()))
    print('  star   ',[r[t][0] if t in r else None for t in rem],sum(min(pc[t],r[t][0] if t in r else 99) for t in rem))
    print('  rss',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
