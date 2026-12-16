import sys, math, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
import santa.mitm_oracle as mo
inst=[]
class Cap(mo.MitmOracle):
    def __init__(s,*a,**k): super().__init__(*a,**k); inst.append(s)
mo.MitmOracle=Cap
p=[p for p in load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv') if p.id=='practice_0057'][0]
lg=[]; mo.solve(p,time_limit=150,log=lg)
o=inst[0]
for e in lg:
    if e['oracle'] is None:
        t=e['t']; o2=mo.MitmOracle(o.pool,p.value_limit)
        t0=time.time(); r=o2.plan(t,30); print(e['bits'],e['planner'],'fresh oracle:',None if r is None else r[0], '%.1fs'%(time.time()-t0), 'old memo:', [ (k,v[0] if v else v) for k,v in o.memo.items() if k[0]==t])
        break
