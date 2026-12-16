import sys, math, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
import numpy as np
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2, tree_cost
from santa.solver import Planner
from santa.p3_backward_budget import _bwd, _isin, _forward2, BudgetTable, replay
R='/home/user/kaggle-santa-2026/data/'
ps={p.id:p for p in load_puzzles(R+'practice_puzzles.csv')}
def state_at(p, prog, frac):
    regs=[None]*48
    for k,v in enumerate(p.starting_values): regs[k]=v
    rem=set(p.targets)-set(p.starting_values); n0=len(rem)
    for op,i,j,d in prog:
        a,b=regs[i],regs[j]
        regs[d]={'+':a+b,'-':a-b,'*':a*b,'/':a//b}[op]; rem.discard(regs[d])
        if len(rem)<=n0*(1-frac): break
    return {v for v in regs if v is not None}, sorted(rem)
def fwd(X,C,L,chunk=2_000_000):
    out=[]; step=max(1,chunk//len(C))
    for i in range(0,len(X),step):
        x=X[i:i+step]; out.append(np.unique(_bwd(np.repeat(x,len(C)),np.tile(C,len(x)),L)[0]))
    return np.unique(np.concatenate(out))
def split(t,A,B,L):
    """return (x,y,op) with x in A, y in B, t = x+y | y-x | x*y, or None"""
    lo=A[A<t]; h=np.flatnonzero(_isin(t-lo,B))
    if len(h): return int(lo[h[0]]),int(t-lo[h[0]]),'+'
    hi=A[A<=L-t]; h=np.flatnonzero(_isin(t+hi,B))
    if len(h): return int(hi[h[0]]),int(t+hi[h[0]]),'-'
    dv=A[(A>1)&(t%np.maximum(A,1)==0)]
    if len(dv):
        h=np.flatnonzero(_isin(t//dv,B))
        if len(h): return int(dv[h[0]]),int(t//dv[h[0]]),'*'
    return None
for pid in sys.argv[2:]:
    p=ps[pid]; L=p.value_limit
    prog=v2(p); S,rem=state_at(p,prog,float(sys.argv[1]))
    Sa=np.array(sorted(S),dtype=np.int64); pl=Planner(S,L,budget=1000)
    Pa=np.array(sorted(pl.P),dtype=np.int64)
    F2=np.unique(_forward2(Pa,Sa,L)); F3=np.unique(np.concatenate([fwd(F2,Sa,L), fwd(Pa,Pa,L)]))
    lv=[(0,Sa),(1,Pa),(2,F2),(3,F3)]
    tab=BudgetTable(S,L,K=3)
    def cost_split(v, maxc=7):
        """(cost upper bound, description) using level sets and one split"""
        for c,A in lv:
            if _isin(np.array([v],dtype=np.int64),A)[0]: return c,('lvl',c)
        for ci,cj in ((1,2),(2,2),(1,3),(2,3),(3,3)):
            if ci+cj+1>maxc: break
            r=split(v,lv[ci][1],lv[cj][1],L)
            if r: return ci+cj+1,(ci,cj)+r
        return None,None
    print(pid,p.family,'log2L',round(math.log2(L),1),'|F3|',len(F3),flush=True)
    for t in rem[:: max(1,len(rem)//5)][:4]:
        t0=time.time(); c_v2=tree_cost(Planner(S,L,budget=1000).plan(t))
        c,desc=cost_split(t)
        ver=''
        if c is not None and desc[0]!='lvl':
            ci,cj,x,y,op=desc
            cx,nx=tab.cost(x); cy,ny=tab.cost(y)
            ok = cx is not None and cy is not None and replay(nx,S,L)==cx and replay(ny,S,L)==cy and {'+':x+y,'-':y-x,'*':x*y}[op]==t
            ver='VERIFIED exact cost(x)=%s cost(y)=%s total<=%s'%(cx,cy,cx+cy+1) if ok else 'NOT verified (%s,%s)'%(cx,cy)
        # residual recursion: nearest F3 neighbours
        i=np.searchsorted(F3,t); best=None; gaps=[]
        for j in list(range(max(0,i-8),i))+list(range(i,min(len(F3),i+8))):
            x=int(F3[j]); r=abs(t-x)
            if r==0: continue
            gaps.append(r)
            cr,_=cost_split(r, maxc=6 if best is None else min(6,best-5))
            if cr is not None and (best is None or 4+cr<best): best=4+cr
        print('   bits=%.1f v2=%d direct-split=%s %s | nearest-F3 gap bits=%.1f residual-recursion best=%s  %.0fs'%(math.log2(t),c_v2,c,ver,math.log2(min(gaps)),best,time.time()-t0),flush=True)
