import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src'); sys.path.insert(0,'.')
from santa.io import load_puzzles, load_submission
from dagstruct import dag
import pandas as pd
ps=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')
cls=pd.read_pickle('all.pkl').set_index('id').cls
rows=[]
for name,path in [('v16','/home/user/kaggle-santa-2026/submissions/v16.csv'),('pub','../pubref/public_124833_reference_only.csv')]:
    sub=load_submission(path)
    for p in ps:
        S,T,rec,order=dag(p,sub[p.id])
        corr=set()
        for v in order:
            op,x,y=rec[v]; vb=v.bit_length(); kind=''
            if op=='*':
                lo=min(x,y).bit_length()
                kind='mul_bal' if lo>=0.3*vb else ('mul_small' if lo<=8 else 'mul_mid')
            elif op in '+-':
                small=min(x,y) if op=='+' else y
                if op=='-' and x<y: small=x
                sb=small.bit_length()
                if sb<=vb-16:
                    kind='addsub_corr'
                    big = x if small is y else y
                    if big in corr and big not in T: kind='addsub_corr_chain'
                    corr.add(v)
                else: kind='addsub_big'
            else: kind='div'
            rows.append((name,cls[p.id],kind, v in T, p.id))
d=pd.DataFrame(rows,columns=["src","cls","kind","tgt","id"])
t=d.groupby(['kind','src']).size().unstack(); t['diff']=t.v16-t.pub; print(t)
for c in ['independent','shared','mixed','multiplicative']:
    t=d[d.cls==c].groupby(['kind','src']).size().unstack(); print(c,(t.v16-t.pub).to_dict())
k=d.groupby(['id','src','kind']).size().unstack(['src','kind'],fill_value=0)
diff=k['v16']-k['pub']
a=pd.read_pickle('all.pkl').set_index('id')
diff['ex_pub']=a.ex_pub; diff['cls']=a.cls; diff['v16']=a.len; diff['pub']=a.pub_len; diff['tbits']=a.tmean_bits.round(1); diff['ns']=a.ns
diff.to_pickle('kinds.pkl')
print(diff.sort_values('ex_pub',ascending=False).head(10).to_string())
print(diff.sort_values('ex_pub',ascending=False).head(10)[['ex_pub','addsub_big','mul_small','mul_bal']].sum())
