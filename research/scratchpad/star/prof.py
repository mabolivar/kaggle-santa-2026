import sys, time, numpy as np, cProfile, pstats
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import tree_cost
from santa.star_match import StarMatcher
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
p=P[4]; m=Machine(p); L=p.value_limit
StarMatcher({3,5,7,11},10**6).match_all([999983])
while m.remaining and len(m.values)<40:
    pl=Planner(m.values,L,budget=300)
    best=min(((tree_cost(n),t,n) for t in sorted(m.remaining) for n in [pl.plan(t)]),key=lambda z:z[:2])
    m.emit_tree(best[2])
pl=Planner(m.values,L,budget=300)
rem=sorted(m.remaining); pc={t:tree_cost(pl.plan(t)) for t in rem}
sm=StarMatcher(m.values,L)
cProfile.run('r=sm.match_all(rem,bounds=pc)','prof.out')
print(sm.stats)
pstats.Stats('prof.out').sort_stats('cumtime').print_stats(22)
