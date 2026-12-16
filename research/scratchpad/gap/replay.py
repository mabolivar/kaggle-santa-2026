import sys, math, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
sys.path.insert(0,'/tmp/claude-0/s/919499637705/scratchpad/gap')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from feat import ops1
import pandas as pd, numpy as np
from collections import Counter, defaultdict

def lb(p):
    S=set(p.starting_values); T=sorted(set(p.targets)-S); lim=p.value_limit
    d1=ops1(S,lim)
    Sl=list(S)
    def in2(t):
        for s in Sl:
            for x in (t-s, s-t, t+s, t*s):
                if x>0 and x in d1: return True
            if t%s==0 and t//s in d1: return True
            if s%t==0 and s//t in d1: return True
        if t%2==0 and t//2 in d1: return True
        r=math.isqrt(t)
        return r*r==t and r in d1
    f=max(S); L={}; k=0; fs=[f]
    while f<lim and k<200:
        f=min(lim,max(f*f,2*f)); fs.append(f); k+=1
    req=[]
    for t in T:
        g=next(i for i,v in enumerate(fs) if v>=t)
        dd=1 if t in d1 else (2 if in2(t) else 3)
        req.append(max(g,dd))
    best=len(T)
    for l in range(1,max(req+[1])+1):
        best=max(best,l-1+sum(r>=l for r in req))
    return len(T), best

def analyse(p, prog):
    S=set(p.starting_values); Tset=set(p.targets)-S
    regs=[None]*48
    for k,v in enumerate(p.starting_values): regs[k]=v
    seen=set(S)           # values ever held
    vals=[]               # per instruction result
    first_target=None
    rebuild_live=rebuild_evicted=0
    for i,(op,a,b,d) in enumerate(prog):
        x,y=regs[a],regs[b]
        v = x+y if op=='+' else x-y if op=='-' else x*y if op=='*' else x//y
        if v in seen:
            if v in regs: rebuild_live+=1
            else: rebuild_evicted+=1
        seen.add(v); regs[d]=v; vals.append((v,op,x,y))
        if first_target is None and v in Tset: first_target=i+1
    # value-level DAG: for distinct values, use counts (distinct consumer values)
    consumers=defaultdict(set)
    created=[]
    cset=set()
    for v,op,x,y in vals:
        if v not in cset:
            cset.add(v); created.append(v)
        consumers[x].add(v); consumers[y].add(v)
    D=len(created)
    helpers=[v for v in created if v not in Tset]
    uses=[len(consumers[v]-{v}) for v in helpers]
    dead=sum(1 for u in uses if u==0)
    tgt_as_op=sum(1 for v in created if v in Tset and len(consumers[v]-{v})>0)
    # live peak: values with a future use held in registers (approx: distinct values with future use)
    lastuse={}
    for i,(v,op,x,y) in enumerate(vals):
        lastuse[x]=i; lastuse[y]=i
    live=set(S); peak=len(S); 
    for i,(v,op,x,y) in enumerate(vals):
        live={u for u in live if lastuse.get(u,-1)>i}
        if lastuse.get(v,-1)>i: live.add(v)
        peak=max(peak,len(live)+0)
    small=sum(1 for v in helpers if v<2**16)
    ops=Counter(op for v,op,x,y in vals)
    return dict(len=len(prog), D=D, rebuild_live=rebuild_live, rebuild_evicted=rebuild_evicted,
                helpers=len(helpers), h_once=sum(1 for u in uses if u==1), dead=dead, tgt_as_op=tgt_as_op,
                peak_live=peak, first_target=first_target or 0, small_helpers=small,
                **{'op'+k:ops.get(k,0) for k in '+-*/'})

if __name__=='__main__':
    ps=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
    name=sys.argv[1]; path=sys.argv[2]
    sub=load_submission(path)
    rows=[]
    for p in ps:
        prog=sub[p.id]; check_program(p,prog)
        r=analyse(p,prog); r['id']=p.id
        if name=='v16': r['nt_new'],r['lb']=lb(p)
        rows.append(r)
    df=pd.DataFrame(rows); df.to_csv(f'rep_{name}.csv',index=False)
    print(name, df.len.sum(), df.D.sum(), df.rebuild_live.sum(), df.rebuild_evicted.sum())
    if name=='v16': print('lb', df.nt_new.sum(), df.lb.sum())
