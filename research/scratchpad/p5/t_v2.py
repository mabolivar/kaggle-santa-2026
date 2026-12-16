import sys,time;sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa.cheapest_next import solve
ps=load_puzzles('data/practice_puzzles.csv')[::4]
for sb,b in [(300,1000),(50,150),(20,60)]:
    T=0;tot=0;mx=0;fam={}
    for p in ps:
        t=time.time();pr=solve(p,budget=b,score_budget=sb);dt=time.time()-t
        T+=dt;mx=max(mx,dt);tot+=len(pr);fam[p.family]=fam.get(p.family,0)+len(pr)
    print(sb,b,tot,round(T/len(ps),3),round(mx,2),fam,flush=True)
