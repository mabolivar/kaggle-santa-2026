import sys, math, collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
R='/home/user/kaggle-santa-2026/data/'
def dmin_growth(p):
    T=set(p.targets)-set(p.starting_values)
    if not T: return 0
    tmin=min(T); M=max(p.starting_values); d=0
    # largest value reachable after d instructions: M -> max(2M, M^2) ...
    while M<tmin:
        M=min(p.value_limit,max(2*M,M*M)); d+=1
    return d   # first target appears at instruction >= d (d>=1)
def dmin_exact(p,depth=3,cap=200000):
    """exact: min #instructions before ANY target can appear (BFS over value sets, registers not binding)"""
    T=set(p.targets)-set(p.starting_values); L=p.value_limit
    fr={frozenset(p.starting_values)}
    for d in range(1,depth+1):
        nx=set()
        for st in fr:
            vl=sorted(st)
            for i,a in enumerate(vl):
                for b in vl[i:]:
                    for w in (a+b,a*b,b-a,(b//a if b%a==0 else 0)):
                        if 0<w<=L and w not in st:
                            if w in T: return d
                            nx.add(st|{w})
            if len(nx)>cap: return d   # give up: only know >= d
        fr=nx
    return depth+1
for f in ['practice_puzzles.csv','puzzles.csv']:
    ps=load_puzzles(R+f); tri=g=e=0
    byf=collections.defaultdict(lambda:[0,0,0])
    for p in ps:
        n=len(set(p.targets)-set(p.starting_values))
        if n==0: continue
        dg=max(1,dmin_growth(p)); de=dmin_exact(p); dd=max(dg,de)
        tri+=n; g+=n+dg-1; e+=n+dd-1
        b=byf[p.family]; b[0]+=n; b[1]+=n+dg-1; b[2]+=n+dd-1
    print(f,'trivial',tri,'growth LB',g,'growth+exactBFS3 LB',e, dict(byf))
