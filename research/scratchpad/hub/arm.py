import sys,time,json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import hub_fix, value_lns
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
sub=load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')
T=float(sys.argv[1]); outf=sys.argv[2]; ids=sys.argv[3:]
value_lns.warmup(ps[ids[0]], sub[ids[0]])
for pid in ids:
    p=ps[pid]; base=sub[pid]
    st={}; t0=time.time()
    tr=hub_fix.fix(p, base, time_limit=T, seed=1, biases=(0.0,2.0,5.0), stats=st)
    tt=time.time()-t0; t0=time.time()
    ct=value_lns.improve(p, [base], time_limit=T, seed=1)
    tc=time.time()-t0
    r=dict(id=pid,v16=len(base),pre=hub_fix.prefix_len(p,base),construct=st.get('construct'),treat=len(tr),ctrl=len(ct),tt=round(tt,1),tc=round(tc,1))
    print(json.dumps(r),flush=True); open(outf,'a').write(json.dumps(r)+'\n')
