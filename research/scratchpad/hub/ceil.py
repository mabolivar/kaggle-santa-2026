import sys,time,json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src'); sys.path.insert(0,'../gap')
from santa.io import load_puzzles, load_submission
from santa.solver import Planner
from santa.cheapest_next import tree_cost
from dagstruct import dag
from collections import defaultdict
ps=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
sub=load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')
out=open('ceil.jsonl','w')
for p in ps:
    S,T,rec,order=dag(p,sub[p.id])
    cons=defaultdict(set)
    for v,(op,x,y) in rec.items(): cons[x].add(v); cons[y].add(v)
    down={}
    for v in reversed(order):
        s=set()
        for c in cons[v]: s|= {c} if c in T else down[c]
        if v in T: s=s|{v}
        down[v]=s
    priv=defaultdict(int)
    for v in order:
        if len(down[v])==1: priv[next(iter(down[v]))]+=1
    pre=next(i for i,v in enumerate(order) if v in T)
    pl=Planner(S,p.value_limit,budget=3000,beam=3)
    best=None; cmin=99
    for t in T:
        c=tree_cost(pl.plan(t)); cmin=min(cmin,c)
        g=priv[t]-c
        if best is None or g>best[0]: best=(g,t.bit_length(),priv[t],c)
    r=dict(id=p.id,n=len(order),nt=len(T),pre=pre,cmin=cmin,gain=best[0],priv=best[2],chain=best[3])
    out.write(json.dumps(r)+'\n')
