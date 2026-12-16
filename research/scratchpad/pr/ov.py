import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import path_relinking as PR
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
subs={k:load_submission(R+f'submissions/{k}.csv') for k in ['v1','v2','v3','v4','v5','v6','v7','v8']}
for i in list(range(1,1000,100))+list(range(51,600,100)):
    pid=f'scored_{i:04d}'; p=puz[pid]; starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
    progs=sorted({tuple(subs[k][pid]) for k in subs},key=len)
    if len(progs)<2: print(pid,'single'); continue
    A,B=[set(PR.closure(PR.lift(p,list(x))[0],roots,starts)) for x in progs[:2]]
    print(pid,len(A),len(B),'shared non-target',len((A&B)-set(roots)))
