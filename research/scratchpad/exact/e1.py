import sys, math, collections, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.cheapest_next import solve as v2
R='/home/user/kaggle-santa-2026/data/'
def exact_small(p, maxstates=3_000_000):
    """exact optimum by BFS over value-SETS (valid when value_limit<=47 so no eviction ever needed... 
    with limit L there are at most L distinct values so 48 registers never bind if L<=48)."""
    L=p.value_limit; assert L<=48
    tg=0
    for t in set(p.targets): tg|=1<<t
    s0=0
    for v in p.starting_values: s0|=1<<v
    if s0&tg==tg: return 0
    seen={s0}; fr=[s0]; d=0
    while fr:
        d+=1; nx=[]
        for s in fr:
            vals=[i for i in range(1,L+1) if s>>i&1]
            new=set()
            for i,a in enumerate(vals):
                for b in vals[i:]:
                    if a+b<=L: new.add(a+b)
                    if a*b<=L: new.add(a*b)
                    if b>a: new.add(b-a)
                    if b%a==0: new.add(b//a)
            for v in new:
                if s>>v&1: continue
                # dominance: only values are monotone-kept; covered targets stay in the set
                s2=s|1<<v
                if s2&tg==tg: return d
                if s2 not in seen:
                    seen.add(s2); nx.append(s2)
            if len(seen)>maxstates: return None
        fr=nx
for f in ['practice_puzzles.csv','puzzles.csv']:
    ps=load_puzzles(R+f)
    small=[p for p in ps if p.value_limit<=48]
    print(f,'limit<=48:',len(small),' limit<=1000:',sum(p.value_limit<=1000 for p in ps),' limit<=1e6',sum(p.value_limit<=10**6 for p in ps))
    tot_o=tot_v=tot_lb=0; nopt=0; unk=0
    t0=time.time()
    for p in small:
        o=exact_small(p); v=len(v2(p)); lb=len(set(p.targets)-set(p.starting_values))
        if o is None: unk+=1; continue
        tot_o+=o; tot_v+=v; tot_lb+=lb; nopt+= (o==v)
        if o!=v: print('  ',p.id,p.starting_values,p.targets,p.value_limit,'opt',o,'v2',v,'lb',lb)
    print('  exact total',tot_o,'v2 total',tot_v,'trivial LB',tot_lb,'v2 optimal on',nopt,'/',len(small),'unknown',unk,'time',round(time.time()-t0,1))
