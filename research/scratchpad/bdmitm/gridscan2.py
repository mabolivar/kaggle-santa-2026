import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa import bd_mitm
P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[1::4][::4][:12]
G = [(th,cap,0,xw,lk) for th in (4,6,8) for cap in (34,38,40,42,44) for xw in (0.25,0.5,1.0) for lk in (2,3,5,8)]
out=open("gridscan2.jsonl","a")
for p in P:
    t=time.perf_counter(); rows=[]
    for cfg in G:
        th,cap,jq,xw,lk=cfg
        D,fwd,_=bd_mitm.backward(p,th,cap,jq,xw,lk)
        try: n=len(bd_mitm.complete(p,D,fwd))
        except Exception as e: n=None
        rows.append((cfg,round(bd_mitm.promise(p,D,fwd),1),n))
    out.write(json.dumps(dict(id=p.id,fam=p.family,rows=rows,t=time.perf_counter()-t))+"\n"); out.flush()
    print(p.id, p.family, round(time.perf_counter()-t,1), min(r[2] for r in rows if r[2]), flush=True)
