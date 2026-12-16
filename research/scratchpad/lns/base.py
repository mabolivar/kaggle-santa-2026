import sys, time; sys.path.insert(0,'/home/user/kaggle-santa-2026/src'); sys.path.insert(0,'.')
from santa.io import *
import value_lns_poc as V
P={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}; S=load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
for pid in sys.argv[2:]:
    st={}; t=time.time(); r=V.improve(P[pid], S[pid], float(sys.argv[1]), stats=st); dt=time.time()-t
    print(pid, len(S[pid]), len(r), st, f"{st['moves']/dt:.0f} moves/s", flush=True)
