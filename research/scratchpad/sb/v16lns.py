import sys, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
from santa.value_lns import improve
P={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
v=load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')
ids=json.load(open('/tmp/claude-0/s/919499637705/scratchpad/sb/subset.json'))
res={}
for pid in ids:
    res[pid]=(len(v[pid]), len(improve(P[pid],[v[pid]],time_limit=30,seed=0)))
    print(pid,res[pid],flush=True)
    json.dump(res,open('/tmp/claude-0/s/919499637705/scratchpad/sb/v16lns.json','w'))
print('TOTAL',sum(a for a,b in res.values()),sum(b for a,b in res.values()))
