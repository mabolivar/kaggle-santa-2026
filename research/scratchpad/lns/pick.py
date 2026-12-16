import sys, random; sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import *
P=load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv'); S=load_submission('/home/user/kaggle-santa-2026/submissions/v11_pr.csv')
poc={'scored_0037','scored_0073','scored_0173','scored_0273','scored_0337','scored_0437','scored_0673','scored_0737'}
ids=sorted([p.id for p in P if p.id not in poc and len(S[p.id])>=20], key=lambda i: len(S[i]))
random.seed(7)
# stratified: 16 puzzles across size quantiles
k=16; pick=[random.choice(ids[i*len(ids)//k:(i+1)*len(ids)//k]) for i in range(k)]
print(' '.join(pick)); print([len(S[i]) for i in pick], sum(len(S[i]) for i in pick))
