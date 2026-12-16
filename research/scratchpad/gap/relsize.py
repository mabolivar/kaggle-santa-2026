import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
sys.path.insert(0,'.')
from santa.io import load_puzzles, load_submission
from dagstruct import dag
import pandas as pd
from collections import Counter
ps=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
cls=pd.read_pickle('all.pkl').set_index('id').cls
rows=[]
for name,path in [('v16','/home/user/kaggle-santa-2026/submissions/v16.csv'),('pub','../pubref/public_124833_reference_only.csv')]:
    sub=load_submission(path)
    for p in ps:
        S,T,rec,order=dag(p,sub[p.id])
        if not T: continue
        tb=max(T).bit_length()
        for v in order:
            if v in T: continue
            op,x,y=rec[v]
            r=min(v.bit_length()/tb,1.0)
            rows.append((name,cls[p.id],min(int(r*10),9),op))
d=pd.DataFrame(rows,columns=['src','cls','rel','op'])
pd.set_option('display.width',200)
t=d.groupby(['rel','src']).size().unstack(); t['diff']=t.v16-t.pub; print(t)
t=d.groupby(['op','src']).size().unstack(); t['diff']=t.v16-t.pub; print(t)
t=d[d.rel.between(3,7)].groupby(['op','src']).size().unstack(); t['diff']=t.v16-t.pub; print('mid-size helpers 30-80%');print(t)
for c in ['independent','shared','mixed','multiplicative']:
    t=d[d.cls==c].groupby(['rel','src']).size().unstack(); print(c, (t.v16-t.pub).to_dict())
