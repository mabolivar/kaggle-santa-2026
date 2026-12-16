import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa import bd_mitm
P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][:50:5]
for p in P:
    row=[p.id,p.family]
    for th in (8,16,24,32):
        D,fwd,_=bd_mitm.backward(p,th,38)
        for mitm,stale in ((0,0),(2,6)):
            st={}; t=time.perf_counter()
            try: n=len(bd_mitm.complete(p,D,fwd,mitm=mitm,mitm_stale=stale,stats=st))
            except Exception as e: n=repr(e)[:20]
            row.append((th,mitm,n,st.get("n_fwd"),round(time.perf_counter()-t,1)))
    print(row,flush=True)
