import sys, time, json
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import path_relinking as PR
from santa import backward_demand as BD
from santa.cheapest_next import solve as v2
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
subs={k:load_submission(R+f'submissions/{k}.csv') for k in ['v1','v2','v3','v4','v5','v6','v7','v8']}
ids=sys.argv[1:] or [f'scored_{i:04d}' for i in range(1,1000,100)]
tot8=tot=0
for pid in ids:
    p=puz[pid]; pool=[subs[k][pid] for k in subs]
    for th,cap,jq in BD.DEFAULT_CONFIGS+((12,38,0),(8,38,1)):
        try: pool.append(BD.solve(p,th,cap,jq))
        except Exception as e: pass
    starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
    L=[]
    for pr in {tuple(x) for x in pool}:
        d,pos=PR.lift(p,list(pr)); L.append(set(PR.closure(d,roots,starts)))
    L.sort(key=len)
    ov = len(L[0]&L[1]-set(roots)) if len(L)>1 else -1
    best,info=PR.path_relink_pool(p,pool,time_limit=float(10))
    n=check_program(p,best); v8=len(subs['v8'][pid]); tot8+=v8; tot+=n
    print(pid,'v8',v8,'PR',n,'d',n-v8,'nT',len(roots),'shared_nontarget(best2)',ov,'of',len(L[0]),info,flush=True)
print('TOTAL v8',tot8,'PR',tot,'gain',tot8-tot,f'{100*(tot8-tot)/tot8:.2f}%')
