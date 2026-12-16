import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import path_relinking as PR
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
subs={k:load_submission(R+f'submissions/{k}.csv') for k in ['v1','v2','v3','v4','v5','v6','v7','v8']}
a=b=0
for pid in sys.argv[1:]:
    p=puz[pid]; best,info=PR.improve(p,[subs[k][pid] for k in subs],time_limit=10)
    n=check_program(p,best); a+=len(subs['v8'][pid]); b+=n
    print(pid,len(subs['v8'][pid]),n,info,flush=True)
print('TOTAL',a,b,f'{100*(a-b)/a:.2f}%')
