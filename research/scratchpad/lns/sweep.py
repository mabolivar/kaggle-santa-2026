import sys, time; sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *; from santa.verify import check_program
from santa import value_lns as V
P=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv'); S=load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
V.warmup(P[0], S[P[0].id])
ids=sorted(P, key=lambda p: len(S[p.id]))
sel=ids[:30]+ids[30::10]
b=a=0; err=0
for p in sel:
    st={}; r=V.improve(p, [S[p.id]], float(sys.argv[1]), stats=st)
    check_program(p, r); assert len(r)<=len(S[p.id])
    if 'errors' in st: err+=1; print(p.id, st['last_error'])
    b+=len(S[p.id]); a+=len(r)
print(len(sel), b, a, 'errors', err)
