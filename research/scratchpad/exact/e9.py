import sys, math, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
import numpy as np
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2, tree_cost
from santa.solver import Planner
from santa.p3_backward_budget import _bwd, _isin, _forward2
from e6 import state_at
R='/home/user/kaggle-santa-2026/data/'
ps={p.id:p for p in load_puzzles(R+'practice_puzzles.csv')}
def fwd(X,C,L,chunk=2_000_000):
    out=[]
    n=len(X)*len(C)
    for i in range(0,len(X),max(1,chunk//len(C))):
        x=X[i:i+max(1,chunk//len(C))]
        out.append(np.unique(_bwd(np.repeat(x,len(C)),np.tile(C,len(x)),L)[0]))
    return np.unique(np.concatenate(out))
for pid in sys.argv[2:]:
    p=ps[pid]; L=p.value_limit
    prog=v2(p); S,rem=state_at(p,prog,float(sys.argv[1]))
    Sa=np.array(sorted(S),dtype=np.int64); pl=Planner(S,L,budget=1000)
    Pa=np.array(sorted(pl.P),dtype=np.int64)
    t0=time.time()
    F2=np.unique(_forward2(Pa,Sa,L))
    F3=np.unique(np.concatenate([fwd(F2,Sa,L), fwd(Pa,Pa,L)]))   # chain + PxP (diamond/self-op omitted: lower bound on F3)
    print(pid,'log2L',round(math.log2(L),1),'|S|',len(S),'|F1|',len(Pa),'|F2|',len(F2),'|F3|',len(F3),'build %.0fs'%(time.time()-t0),flush=True)
    for t in rem[:: max(1,len(rem)//5)][:5]:
        t0=time.time(); c_v2=tree_cost(Planner(S,L,budget=1000).plan(t))
        res={}
        for name,A,B,c in (('F2+F2',F2,F2,5),('F3+F2',F2,F3,6),('F3+F3',F3,F3,7)):
            lo=A[A<t]
            w_add=int(_isin(t-lo,B).sum())
            hi=A[A<=L-t]; w_sub=int(_isin(t+hi,B).sum())
            dv=A[(A>1)&(t%np.maximum(A,1)==0)]; w_mul=int(_isin(t//dv,B).sum()) if len(dv) else 0
            res[name]=(c,w_add,w_sub,w_mul)
        best=min([c for c,a,b,m in res.values() if a+b+m>0],default=None)
        print('   t bits=%.1f v2cost=%d  tree-split cost found=%s  (cost,#add,#sub,#mul witnesses): %s  %.1fs'%(math.log2(t),c_v2,best,res,time.time()-t0),flush=True)
