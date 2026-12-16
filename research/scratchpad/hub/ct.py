import sys,time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import hub_fix
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
sub=load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')
for pid in sys.argv[1:]:
    p=ps[pid]
    for b in (0.0, 2.0, 5.0):
        t0=time.time(); prog=hub_fix.construct(p, sub[pid], base_bias=b)
        print(pid, 'v16',len(sub[pid]),'pre',hub_fix.prefix_len(p,sub[pid]),'bias',b,'cons',len(prog),'newpre',hub_fix.prefix_len(p,prog), round(time.time()-t0,1),'s',flush=True)
