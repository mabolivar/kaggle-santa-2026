import sys, math, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
import numpy as np, pandas as pd
from itertools import combinations

def ops1(S, lim):
    out=set()
    S=list(S)
    for a in S:
        for b in S:
            for v in (a+b, a-b, a*b):
                if 0<v<=lim: out.add(v)
            if a%b==0: out.add(a//b)
    return out

def feats(p):
    S=set(p.starting_values); T=sorted(set(p.targets)-S)
    lim=p.value_limit
    nt=len(T)
    bits=[t.bit_length() for t in T] or [0]
    base=sorted(S|set(T))
    # multiples: t divisible by another target/start u (1<u<t)
    mult=0; near=0; smallq=0
    for t in T:
        if any(u>1 and u<t and t%u==0 for u in base): mult+=1
        # near: some other value within t*2^-20 or abs diff < 2^16
        if any(u!=t and abs(u-t) < max(2**16, t>>20) for u in base): near+=1
        # small-ratio relation: t = k*u + r with small k<=64, |r|< 2^16
        if any(u>1 and u<t and t//u<=64 and min(t%u, u-t%u) < 2**16 for u in base): smallq+=1
    d1=ops1(S,lim)
    in1=sum(t in d1 for t in T)
    # depth-2 reachability check
    in2=0
    Sl=list(S)
    for t in T:
        if t in d1: in2+=1; continue
        ok=False
        for s in Sl:
            for x in (t-s, s-t, t+s, t*s, s//t if t and s%t==0 else 0, t//s if t%s==0 else 0):
                if x>0 and x in d1: ok=True;break
            if ok:break
        if not ok:
            for x in (t//2 if t%2==0 else 0, math.isqrt(t) if math.isqrt(t)**2==t else 0):
                if x and x in d1: ok=True
        in2+=ok
    lt=[math.log2(t) for t in T] or [0]
    return dict(id=p.id, nt=nt, ns=len(S), smax=max(S), lim_bits=lim.bit_length(),
                tmax_bits=max(bits), tmean_bits=float(np.mean(bits)), tmin_bits=min(bits),
                logspread=max(lt)-min(lt), mult=mult/ max(nt,1), near=near, smallq=smallq/max(nt,1),
                in1=in1, in2=in2, sumbits=sum(bits), family=p.family, lb=p.lower_bound)

if __name__=='__main__':
    for name in ['practice_puzzles','puzzles']:
        ps=load_puzzles(f'/home/user/kaggle-santa-2026/data/{name}.csv')
        df=pd.DataFrame([feats(p) for p in ps])
        df.to_csv(f'/tmp/claude-0/s/919499637705/scratchpad/gap/feat_{name}.csv',index=False)
