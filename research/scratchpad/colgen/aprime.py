import sys, json, glob
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.path_relinking import lift, closure, realise
from santa import colgen
import numpy as np
R='/home/user/kaggle-santa-2026/'
P={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
for fn,names in (('res20.json',['v12','v11_pr','star_match','mitm_fast','bd_search','v10','v8','vr128']),('raw8.json',['star_match','mitm_fast','bd_search','v8','vr128'])):
    subs={f:load_submission(R+f'submissions/{f}.csv') for f in names}
    rows=json.load(open(fn)); ta=tap=tb=tc=0
    for r in rows:
        i=r['id']; p=P[i]; st=set(p.starting_values); roots=[t for t in p.targets if t not in st]
        best=10**9; who=None
        for f in names:
            d,pos=lift(p,subs[f][i]); o=closure(d,roots,st,pos); dd={v:d[v] for v in o}
            pr=realise(p,dd,[pos]); L=len(pr) if pr else len(subs[f][i])
            if L<best: best=L; who=f
        e=[r[m+'_st'].get('error') or r[m+'_st'].get('unsched') for m in ('seed','full')]
        print(i,r['a'],best,who,r['seed'],r['full'],e)
        ta+=r['a'];tap+=min(best,r['a']);tb+=r['seed'];tc+=r['full']
    print(fn,ta,tap,tb,tc)
# dual check
for i in ['scored_0055','scored_0655','scored_0455']:
    pool=[s[i] for s in subs.values()]
    cg=colgen._CG(P[i],sorted(pool,key=len),{}); cg.expand(); cg.cg(__import__('time').time()+8,max_iter=8)
    print(i,'max sum_t pi',cg.PI.sum(0).max(), cg.z_rmp)
