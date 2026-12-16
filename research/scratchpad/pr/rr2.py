import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import path_relinking as PR
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
v8=load_submission(R+'submissions/v8.csv')
tot8=totr=0
for pid in sys.argv[1:]:
    p=puz[pid]; starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
    d,pos=PR.lift(p,v8[pid]); cur={x:d[x] for x in PR.closure(d,roots,starts,pos)}
    c0=len(cur); t0=time.time()
    a=PR.descend(p,cur,t0+15,targets_only=True); ta=time.time()-t0
    pa=PR.realise(p,a,[pos]); t0=time.time()
    b=PR.descend(p,cur,t0+15); tb=time.time()-t0
    pb=PR.realise(p,b,[pos])
    best=min([x for x in (v8[pid],pa,pb) if x],key=len); check_program(p,best)
    tot8+=len(v8[pid]); totr+=len(best)
    print(pid,'v8',len(v8[pid]),'lift',c0,'RR-targets',len(a),'emit',pa and len(pa),f'{ta:.1f}s','RR-all',len(b),'emit',pb and len(pb),f'{tb:.1f}s',flush=True)
print('TOTAL',tot8,totr,f'{100*(tot8-totr)/tot8:.2f}%')
