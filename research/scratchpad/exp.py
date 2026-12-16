import sys,time,collections
sys.path.insert(0,'src')
from santa.io import load_puzzles
ps=load_puzzles('data/practice_puzzles.csv')
def fwd(S,limit,cap=200000):
    S=sorted(S); out={}
    for i,a in enumerate(S):
        for b in S[i:]:
            for v in (a+b,a*b):
                if v<=limit: out.setdefault(v,1)
            if b>a:
                out.setdefault(b-a,1)
                if b%a==0: out.setdefault(b//a,1)
        if len(out)>cap: break
    return out
def back(t,ops,limit,depth,F,best):
    # DFS backward chain; returns min total cost = steps + F cost
    stack=[(t,0)]; seen={t:0}; res=None; nodes=0
    while stack:
        v,k=stack.pop(); nodes+=1
        if v in F:
            c=k+F[v]
            if res is None or c<res: res=c
        if k>=depth or (res is not None and k+1>=res): continue
        nxt=[]
        for a in ops:
            if v>a: nxt.append(v-a)
            if v+a<=limit: nxt.append(v+a)
            if a>v: nxt.append(a-v)
            if a>1 and v%a==0: nxt.append(v//a)
            if a>1 and v*a<=limit: nxt.append(v*a)
            if a%v==0 and a>v: nxt.append(a//v)
        for u in nxt:
            if seen.get(u,99)>k+1:
                seen[u]=k+1; stack.append((u,k+1))
    return res,nodes
fam=sys.argv[1]; D=int(sys.argv[2])
n=0
for p in ps:
    if p.family!=fam: continue
    n+=1
    if n>3: break
    S0=set(p.starting_values); lim=p.value_limit
    F={v:0 for v in S0}
    f1=fwd(S0,lim)
    for v in f1: F.setdefault(v,1)
    f2=fwd(set(F),lim)
    for v in f2: F.setdefault(v,2)
    ops=sorted(v for v,c in F.items() if c<=1)
    t0=time.time(); res=[]
    for t in p.targets[:10]:
        r,nodes=back(t,ops,lim,D,F,None); res.append((r,nodes))
    print(p.id,len(S0),'ops',len(ops),'F',len(F),res,'%.1fs'%(time.time()-t0))
