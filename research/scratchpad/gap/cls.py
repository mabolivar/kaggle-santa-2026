import pandas as pd
def classify(r):
    if r.lim_bits<=8 or (r.nt<=4 and r.tmax_bits<=12): return 'tiny'
    if r.logspread<4.5 and r.mult<0.2: return 'independent'
    if r.tmean_bits<23:
        if r.logspread>=12: return 'multiplicative'
        return 'shared' if r.mult>=0.4 else 'mixed'
    if r.smallq>=0.5 or (r.tmean_bits<29.5 and r.smallq>=0.3): return 'multiplicative'
    if r.smallq>=0.22 or r.near/max(r.nt,1)>=0.12 or r.mult>=0.5: return 'shared'
    return 'mixed'
if __name__=='__main__':
    d=pd.read_csv('feat_practice_puzzles.csv')
    d['pred']=d.apply(classify,axis=1)
    print(pd.crosstab(d.family,d.pred)); print('acc',(d.pred==d.family).mean())
    s=pd.read_csv('feat_puzzles.csv'); s['pred']=s.apply(classify,axis=1); print(s.pred.value_counts())
