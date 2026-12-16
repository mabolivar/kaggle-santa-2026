import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa import bd_mitm
P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][int(sys.argv[1])::int(sys.argv[2])]
G = bd_mitm.grid(looks=(1,3))
out=open("gridscan.jsonl","a")
for p in P:
    t=time.perf_counter(); rows=[]
    for cfg in G:
        th,cap,jq,xw,lk=cfg
        D,fwd,_=bd_mitm.backward(p,th,cap,jq,xw,lk)
        pr=bd_mitm.promise(p,D,fwd)
        try: n=len(bd_mitm.complete(p,D,fwd))
        except Exception as e: n=None
        rows.append((cfg,round(pr,1),n))
    out.write(json.dumps(dict(id=p.id,fam=p.family,rows=rows,t=time.perf_counter()-t))+"\n"); out.flush()
    print(p.id, round(time.perf_counter()-t,1), min(r[2] for r in rows if r[2]), flush=True)
