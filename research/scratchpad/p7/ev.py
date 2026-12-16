import sys,time,collections
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
from santa.verify import check_program
from santa import solver, cheapest_next
from santa.polish import polish
R='/home/user/kaggle-santa-2026/'
pr=load_puzzles(R+'data/practice_puzzles.csv')[::4]+load_puzzles(R+'data/puzzles.csv')[:100]
tot=collections.Counter();fam=collections.defaultdict(collections.Counter);inv=0;tp=0
for p in pr:
  for name,f in (('v1',lambda p:solver.solve(p,budget=1000,beam=3)),('v2',cheapest_next.solve)):
    prog=f(p);t=time.time();q=polish(p,prog);tp+=time.time()-t
    try:check_program(p,q)
    except Exception:inv+=1
    k=name;tot[k]+=len(prog)-len(q);tot[k+'_n']+=len(prog);fam[p.family][k]+=len(prog)-len(q)
print(dict(tot),'invalid',inv,'polish_s',round(tp,1))
for k,v in fam.items():print(k,dict(v))
S=load_puzzles(R+'data/puzzles.csv');sub=load_submission(R+'submissions/v2.csv')
b=a=0;out={};ok=True;t=time.time()
for p in S:
  q=polish(p,sub[p.id]);b+=len(sub[p.id]);a+=len(q);out[p.id]=q
  try:check_program(p,q)
  except Exception:ok=False
print('v2.csv',len(S),b,a,ok,round(time.time()-t,1))
if ok:write_submission(R+'submissions/v2_polished.csv',out)
