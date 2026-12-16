import sys, time, json, dataclasses
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import value_lns
import pandas as pd
regs=int(sys.argv[1]); T=float(sys.argv[2])
d=pd.read_pickle('all.pkl')
ids=[]
for c in ['independent','shared','mixed','multiplicative']:
    g=d[d.cls==c].sort_values('len').reset_index(drop=True)
    ids+= [g.id[int(q*(len(g)-1))] for q in (0.2,0.45,0.7,0.95)]
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
sub=load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')
value_lns.warmup(ps[ids[0]], sub[ids[0]])
out=open(f'lns_r{regs}.jsonl','w')
for pid in ids:
    p=dataclasses.replace(ps[pid], registers=regs)
    st={}
    t=time.time()
    best=value_lns.improve(p, sub[pid], time_limit=T, seed=3, stats=st)
    r=dict(id=pid, cls=d.set_index('id').cls[pid], v16=len(sub[pid]), pub=int(d.set_index('id').pub_len[pid]), lns=len(best), sec=round(time.time()-t,1), **{k:v for k,v in st.items() if k!='last_error'})
    out.write(json.dumps(r)+'\n'); out.flush()
