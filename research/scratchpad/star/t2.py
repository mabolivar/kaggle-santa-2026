import sys, time, numpy as np
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.solver import Machine, Planner
from santa.cheapest_next import tree_cost
from santa.star_match import StarMatcher
P=load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')
StarMatcher({3,5,7,11},10**6).match_all([999983])
for idx in (4,7,17,1):
    p=P[idx]; m=Machine(p); L=p.value_limit
    while m.remaining and len(m.values)<40:
        pl=Planner(m.values,L,budget=300)
        best=min(((tree_cost(n),t,n) for t in sorted(m.remaining) for n in [pl.plan(t)]),key=lambda z:z[:2])
        m.emit_tree(best[2])
    pl=Planner(m.values,L,budget=300)
    rem=sorted(m.remaining); pc={t:tree_cost(pl.plan(t)) for t in rem}
    for kw in (dict(residual=False,qcap=5_000_000),):
        t0=time.time(); sm=StarMatcher(m.values,L,**kw); r=sm.match_all(rem, collect_hubs=True); tm=time.time()-t0
        st=sm.stats
        print(p.id,L.bit_length(),kw,'n',len(rem),'matched',len(r),'costs',dict(sorted(st.get('levels',{}).items())),'kinds',st.get('kinds'),'sum(min w planner)',sum(min(pc[t],r[t][0] if t in r else 99) for t in rem),'planner',sum(pc.values()),'s',round(tm,2))
        print('    round0 entries/target by bc',[round(x/len(rem)) for x in st['round0_bc']],{k:v for k,v in st.items() if 'hub' in k or '_vals' in k and k!='stream_vals'})
