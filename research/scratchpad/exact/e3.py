import sys, math, collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Planner
R='/home/user/kaggle-santa-2026/data/'
ps=load_puzzles(R+'practice_puzzles.csv')
# cost of each target given ALL other targets + starts are available (most favourable state)
agg=collections.defaultdict(collections.Counter)
for p in ps:
    A=set(p.starting_values)|set(p.targets)
    for t in set(p.targets)-set(p.starting_values):
        S=A-{t}
        pl=Planner(S,p.value_limit,budget=1,beam=1)
        c=1 if t in pl.P else (2 if pl.two_step(t) else 3)
        agg[p.family][c]+=1
        # using only smaller values
        S2={x for x in S if x<t} | set(p.starting_values)
        pl=Planner(S2,p.value_limit,budget=1,beam=1)
        c=1 if t in pl.P else (2 if pl.two_step(t) else 3)
        agg[p.family+'_smaller'][c]+=1
for f in sorted(agg):
    c=agg[f]; n=sum(c.values()); print(f,n,{k:round(v/n,3) for k,v in sorted(c.items())})
