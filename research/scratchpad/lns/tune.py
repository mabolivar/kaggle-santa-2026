import sys, time, json; sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
from santa import value_lns as V
P={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}; S=load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
V.warmup(P['scored_0842'], S['scored_0842'])
T=float(sys.argv[1]); prm=json.loads(sys.argv[2]); ids=sys.argv[3].split(',')
tot=0; mv=0; wall=0; cpu=0
for pid in ids:
    st={}; t=time.time(); c=time.process_time(); r=V.improve(P[pid], S[pid], T, stats=st, **prm); wall+=time.time()-t; cpu+=time.process_time()-c
    tot+=len(r); mv+=st['moves']
    print(pid, len(S[pid]), len(r), st['moves'], flush=True)
print('TOTAL', sys.argv[2], tot, f"moves/s {mv/wall:.0f} cpu/wall {cpu/wall:.2f}", flush=True)
