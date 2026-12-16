import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
import pandas as pd
from collections import defaultdict, Counter

def dag(p, prog):
    regs=[None]*48
    for k,v in enumerate(p.starting_values): regs[k]=v
    S=set(p.starting_values); T=set(p.targets)-S
    rec={}; order=[]
    for op,a,b,d in prog:
        x,y=regs[a],regs[b]
        v = x+y if op=='+' else x-y if op=='-' else x*y if op=='*' else x//y
        regs[d]=v
        if v not in rec and v not in S: rec[v]=(op,x,y); order.append(v)
    return S,T,rec,order

def struct(p, prog):
    S,T,rec,order=dag(p,prog)
    cons=defaultdict(set)
    for v,(op,x,y) in rec.items():
        cons[x].add(v); cons[y].add(v)
    # downstream targets: reverse topological
    down={}
    for v in reversed(order):
        s=set()
        for c in cons[v]: s|= {c} if c in T else down[c]
        down[v]=s
    H=[v for v in order if v not in T]
    priv=sum(1 for v in H if len(down[v])==1)
    shared=sum(1 for v in H if len(down[v])>=2)
    dead=sum(1 for v in H if len(down[v])==0)
    ft=next(i for i,v in enumerate(order) if v in T) if T else 0
    pre=order[:ft]
    pre_shared=sum(1 for v in pre if len(down[v])>=2)
    tb=max(T).bit_length() if T else 1
    hb=Counter()
    for v in H:
        r=v.bit_length()/tb
        hb['h_small' if v<2**16 else ('h_mid' if r<0.75 else 'h_big')]+=1
    # per-target private cone size vs target bits
    pc=Counter(); 
    for v in H:
        if len(down[v])==1: pc[next(iter(down[v]))]+=1
    fan=Counter(min(len(down[v]),5) for v in H)
    dbl=sum(1 for v,(op,x,y) in rec.items() if op=='+' and x==y)
    sq=sum(1 for v,(op,x,y) in rec.items() if op=='*' and x==y)
    # targets whose recipe uses another target
    t_from_t=sum(1 for v in T if v in rec and (rec[v][1] in T or rec[v][2] in T))
    # depth (longest path) 
    dep={s:0 for s in S}
    for v in order:
        op,x,y=rec[v]; dep[v]=1+max(dep[x],dep[y])
    return dict(id=p.id, nt=len(T), priv=priv, shared=shared, dead=dead, pre=ft, pre_shared=pre_shared,
                dbl=dbl, sq=sq, t_from_t=t_from_t, maxdepth=max(dep.values()), **hb, **{f'fan{k}':n for k,n in fan.items()}), {t:(t.bit_length(),pc[t]) for t in T}

if __name__=='__main__':
    ps=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
    rows=[]; cones=[]
    for name,path in [('v16','/home/user/kaggle-santa-2026/submissions/v16.csv'),('pub','../pubref/public_124833_reference_only.csv')]:
        sub=load_submission(path)
        for p in ps:
            r,c=struct(p,sub[p.id]); r['src']=name; rows.append(r)
            for t,(b,n) in c.items(): cones.append(dict(src=name,id=p.id,bits=b,cone=n))
    pd.DataFrame(rows).to_csv('struct2.csv',index=False); pd.DataFrame(cones).to_csv('cones2.csv',index=False)
