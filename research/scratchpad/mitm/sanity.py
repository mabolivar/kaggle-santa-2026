import sys, math, time, resource
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2, tree_cost
from santa.solver import Planner
from santa.mitm_oracle import MitmOracle
def state_at(p, prog, frac):
    regs=[None]*48
    for k,v in enumerate(p.starting_values): regs[k]=v
    rem=set(p.targets)-set(p.starting_values); n0=len(rem)
    for op,i,j,d in prog:
        a,b=regs[i],regs[j]
        regs[d]={'+':a+b,'-':a-b,'*':a*b,'/':a//b}[op]; rem.discard(regs[d])
        if len(rem)<=n0*(1-frac): break
    return {v for v in regs if v is not None}, sorted(rem)
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')}
depth=int(sys.argv[1])
for pid in sys.argv[2:]:
    p=ps[pid]; L=p.value_limit
    S,rem=state_at(p,v2(p),0.5)
    o=MitmOracle(S,L,depth=depth)
    print(pid,p.family,len(S),o.sizes,'build %.1fs'%o.build_time, 'rss MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,flush=True)
    for t in rem[::max(1,len(rem)//5)][:5]:
        t0=time.time(); cv=tree_cost(Planner(S,L,budget=1000).plan(t))
        r=o.plan(t,cv)
        print('  bits %.1f v2 %d oracle %s  %.1fs'%(math.log2(t),cv,None if r is None else r[0],time.time()-t0),o.stats,flush=True)
