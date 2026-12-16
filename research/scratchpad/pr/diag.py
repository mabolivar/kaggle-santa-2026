import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import path_relinking as PR
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
subs={k:load_submission(R+f'submissions/{k}.csv') for k in ['v1','v2','v3','v4','v5','v6','v7','v8']}
for pid in sys.argv[1:]:
    p=puz[pid]; starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
    progs=sorted({tuple(subs[k][pid]) for k in subs},key=len)
    L=[PR.lift(p,list(x)) for x in progs]
    for i in range(min(3,len(L))):
        for j in range(min(3,len(L))):
            if i==j: continue
            c0,pts=PR.relink(p,L[i][0],L[j][0],None,None,time.time()+20)
            print(pid,len(progs[i]),'->',len(progs[j]),'path',[c for c,_ in pts][:60])
