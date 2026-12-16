import sys,time
sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa.p4_hub_share import solve
from santa.verify import check_program
ps=load_puzzles('data/practice_puzzles.csv')[::4]
tot=0;mx=0
for p in ps:
    t=time.time();pr=solve(p);check_program(p,pr);d=time.time()-t
    tot+=len(pr);mx=max(mx,d)
print(len(ps),tot,round(mx,2))
