import sys, time; sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
t=time.time(); from santa import value_lns as V
P={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}; S=load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
V.improve(P['scored_0842'], S['scored_0842'], 0.5); print('warm', time.time()-t, flush=True)
T=float(sys.argv[1])
for pid in sys.argv[2:]:
    st={}; t=time.time(); c0=time.process_time(); r=V.improve(P[pid], S[pid], T, stats=st); dt=time.time()-t; cpu=time.process_time()-c0
    print(pid, len(S[pid]), len(r), f"{st['moves']/dt:.0f} moves/s cpu/wall={cpu/dt:.2f}", st, flush=True)
