import sys, math, collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles

def factorint(n,limit=10**5):
    f={};d=2
    while d*d<=n and d<limit:
        while n%d==0: f[d]=f.get(d,0)+1; n//=d
        d+=1 if d==2 else 2
    if n>1: f[n]=1
    return f
R='/home/user/kaggle-santa-2026/data/'
ps=load_puzzles(R+'practice_puzzles.csv')
seen=collections.Counter()
for p in ps:
    if p.family in('tiny',) or seen[p.family]>=2: continue
    seen[p.family]+=1
    print('==',p.family,p.id,p.starting_values,'limit',p.value_limit, p.design_tier)
    T=sorted(p.targets)
    for t in T:
        f=factorint(t)
        near=[(u,t-u) for u in T if u<t and (t-u)<max(10**4, t//10**4)]
        mult=[(u,t//u) for u in T if u<t and t%u==0]
        print('  ',t,dict(f),'near',near[:3],'mult',mult[:3])
