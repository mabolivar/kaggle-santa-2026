import sys, math, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
import numpy as np
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2, tree_cost
from santa.solver import Planner
from santa.p3_backward_budget import _bwd, _isin, _forward2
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
def bw(vals,S,L):
    X=np.repeat(vals,len(S)); C=np.tile(S,len(vals))
    return np.unique(_bwd(X,C,L)[0])
rng=np.random.default_rng(0)
if __name__!="__main__": sys.argv=sys.argv[:2]
for pid in sys.argv[2:]:
    p=ps[pid]; L=p.value_limit
    prog=v2(p)
    S,rem=state_at(p,prog,float(sys.argv[1]))
    Sa=np.array(sorted(S),dtype=np.int64)
    pl=Planner(S,L,budget=1000)
    Pa=np.array(sorted(pl.P),dtype=np.int64)
    F2=np.unique(_forward2(Pa,Sa,L))
    print(pid,p.family,'log2L',round(math.log2(L),1),'v2len',len(prog),'ntg',len(p.targets),'|S|',len(S),'|F1|',len(Pa),'|F2|',len(F2),'rem',len(rem),flush=True)
    for t in rem[:: max(1,len(rem)//5)][:5]:
        t0=time.time()
        c_v2=tree_cost(Planner(S,L,budget=1000).plan(t))
        b1=bw(np.array([t],dtype=np.int64),Sa,L); b2=bw(b1,Sa,L); b3=bw(b2,Sa,L)
        res={}
        res[1]=int(t in pl.P); res[2]=int(_isin(b1,Pa).sum()); res[3]=int(_isin(b1,F2).sum())
        res[4]=int(_isin(b2,F2).sum()); res[5]=int(_isin(b3,F2).sum())
        # cost 6 (chain) Monte-Carlo: sample of B3 -> B4 sample meet F2
        ns=min(len(b3),100000); smp=rng.choice(b3,ns,replace=False)
        b4=bw(smp,Sa,L); h6=int(_isin(b4,F2).sum())
        est6=h6*len(b3)/ns
        # 7: sample of that b4 sample -> b5
        ns2=min(len(b4),100000); smp2=rng.choice(b4,ns2,replace=False)
        b5=bw(smp2,Sa,L); h7=int(_isin(b5,F2).sum()); est7=h7*(len(b4)/ns2)*(len(b3)/ns)
        mn=next((k for k in range(1,6) if res[k]),None)
        print('   t=%d bits=%.1f v2cost=%d exact-chain-min<=5:%s witnesses@k:%s |B3|=%.2e est#wit@6=%.1f est#wit@7=%.1f  %.1fs'%(t,math.log2(t),c_v2,mn,res,len(b3),est6,est7,time.time()-t0),flush=True)
