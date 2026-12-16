import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa import bd_mitm
P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][:50:5]
setups = json.loads(sys.argv[1])
tot = [0]*len(setups); tt=[0]*len(setups)
for p in P:
    row=[p.id[-4:],p.family[:5]]
    for k,(th,cap,kw) in enumerate(setups):
        D,fwd,_=bd_mitm.backward(p,th,cap)
        st={}; t=time.perf_counter()
        n=len(bd_mitm.complete(p,D,fwd,stats=st,**kw)); dt=time.perf_counter()-t
        tot[k]+=n; tt[k]+=dt
        row.append((n,round(dt,1)))
    print(row,flush=True)
print("TOT",tot,[round(x/len(P),1) for x in tt])
