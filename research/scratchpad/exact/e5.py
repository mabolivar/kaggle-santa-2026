import sys, math, collections, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
R='/home/user/kaggle-santa-2026/data/'
def step_vals(vals, L):
    out=set()
    vl=sorted(vals)
    for i,a in enumerate(vl):
        for b in vl[i:]:
            if a+b<=L: out.add(a+b)
            if a*b<=L: out.add(a*b)
            if b>a:
                out.add(b-a)
                if b%a==0: out.add(b//a)
        out.add(1)
    return out-set(vals)
def forward(S, L, depth, cap=400000):
    """exact: min program length producing each value, programs from S only (all programs up to `depth`)."""
    cost={v:0 for v in S}
    fr=[frozenset(S)]; seen={fr[0]}
    for d in range(1,depth+1):
        nx=[]
        for st in fr:
            for v in step_vals(st,L):
                if v not in cost: cost[v]=d
                if d<depth:
                    s2=st|{v}
                    if s2 not in seen: seen.add(s2); nx.append(s2)
            if len(seen)>cap: break
        fr=nx
    return cost
def backward(t, ops, fcost, L, maxc, cap=300000):
    """ops: list of (a, cost_of_a) ; chain search backward; returns best total cost found"""
    best=None
    fr={t:0}; allseen={t:0}
    import heapq
    pq=[(0,t)]; n=0
    while pq:
        c,v=heapq.heappop(pq)
        if allseen.get(v,99)<c: continue
        if v in fcost:
            tot=c+fcost[v]
            if best is None or tot<best: best=tot
        if best is not None and c+1>=best: break
        n+=1
        if n>cap: break
        for a,ca in ops:
            c2=c+ca+1
            if c2>maxc or (best is not None and c2>=best): continue
            cand=[v+a]
            if v>a: cand.append(v-a)
            if a>v: cand.append(a-v)
            if v%a==0 and a>1: cand.append(v//a)
            if v*a<=L and a>1: cand.append(v*a)
            if a%v==0: cand.append(a//v)
            for u in cand:
                if 0<u<=L and allseen.get(u,99)>c2:
                    allseen[u]=c2; heapq.heappush(pq,(c2,u))
    return best
ps=[p for p in load_puzzles(R+'practice_puzzles.csv')]
fam=sys.argv[1]; npz=int(sys.argv[2]); maxc=int(sys.argv[3])
sel=[p for p in ps if p.family==fam][:npz]
for p in sel:
    S=set(p.starting_values); L=p.value_limit; k=len(S)
    t0=time.time()
    depth=4 if k<=2 else 3
    fc=forward(S,L,depth)
    f1=[v for v,c in fc.items() if c==1]
    ops=[(a,0) for a in S]+[(a,1) for a in f1]
    res=[]
    for t in sorted(set(p.targets)-S):
        res.append(backward(t,ops,fc,L,maxc))
    print(p.id,fam,'k',k,'log2L',round(math.log2(L),1),'|F|',len(fc),'costs',res,'time',round(time.time()-t0,1),flush=True)
