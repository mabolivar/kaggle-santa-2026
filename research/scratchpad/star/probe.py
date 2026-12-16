import sys, time, numpy as np, math
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import tree_cost
from santa.mitm_oracle import _fwd_vals, _cross, _selfop
from santa.p3_backward_budget import _forward2
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
for idx in (4,7,17,1):
    p=P[idx]; m=Machine(p); L=p.value_limit
    while m.remaining and len(m.values)<40:
        pl=Planner(m.values,L,budget=300)
        best=min(((tree_cost(n),t,n) for t in sorted(m.remaining) for n in [pl.plan(t)]),key=lambda z:z[:2])
        m.emit_tree(best[2])
    S=np.array(sorted(m.values),dtype=np.int64)
    pl=Planner(set(m.values),L,budget=1)
    F1=np.array(sorted(pl.P),dtype=np.int64)
    F2=np.unique(_forward2(F1,S,L))
    t0=time.time()
    parts=_cross(F2,S,L)+_cross(F1,F1,L,triangle=True)
    raw=sum(len(x) for x in parts)
    F3=np.unique(np.concatenate(parts)); 
    print(p.id,p.family,'Lbits',L.bit_length(),'start',p.starting_values[:6],'ntgt',len(p.targets),'rem',len(m.remaining),'S',len(S),'F1',len(F1),'F2',len(F2),'F3',len(F3),'raw',raw,round(time.time()-t0,1))
    for nm,F in (('F1',F1),('F2',F2),('F3',F3)):
        bl=np.floor(np.log2(F.astype(np.float64))).astype(int)
        h=np.bincount(bl,minlength=62)
        print(nm,' '.join(f'{b}:{h[b]/2.0**b:.1e}' for b in range(4,L.bit_length(),4)))
