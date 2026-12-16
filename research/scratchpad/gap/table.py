import pandas as pd, numpy as np
from cls import classify
f=pd.read_csv('feat_puzzles.csv'); f['cls']=f.apply(classify,axis=1); f=f.drop(columns=['lb','family'])
v=pd.read_csv('rep_v16.csv'); pub=pd.read_csv('rep_pub.csv')
d=f.merge(v,on='id').merge(pub[['id','len','helpers','h_once','peak_live','first_target','tgt_as_op']].rename(columns=lambda c: c if c=='id' else 'pub_'+c),on='id')
pools=['vr128','detlns_dagger','detlns_vr128','star_match','mitm_fast','bd_search','bd_beam_bits','v10']
for n in pools: d['L_'+n]=pd.read_csv(f'rep_{n}.csv').len.values
d['ex_lb']=d.len-d.lb; d['ex_pub']=d.len-d.pub_len
d['bits_b']=pd.cut(d.tmean_bits,[0,10,20,30,40,50,70],right=False)
d.to_pickle('all.pkl')
def tab(g):
    return pd.Series(dict(n=len(g), v16=g.len.sum(), lb=g.lb.sum(), pub=g.pub_len.sum(),
        ex_lb=g.ex_lb.sum(), ex_pub=g.ex_pub.sum(), share_gap=g.ex_pub.sum()/d.ex_pub.sum(),
        v16_lb=g.len.sum()/g.lb.sum(), pub_lb=g.pub_len.sum()/g.lb.sum(), v16_pub=g.len.sum()/g.pub_len.sum(),
        per_tgt_v16=g.len.sum()/g.nt_new.sum(), per_tgt_pub=g.pub_len.sum()/g.nt_new.sum()))
pd.set_option('display.width',250)
for key in ['cls','bits_b','ns']:
    t=d.groupby(key,observed=True).apply(tab); t.loc['ALL']=tab(d)
    print(t.round(3).to_string()); print()
t=d.groupby(['cls','bits_b'],observed=True).apply(tab); print(t[t.n>=5].round(2).to_string())
