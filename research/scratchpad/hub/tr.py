import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src'); sys.path.insert(0,'../gap')
from santa.io import load_puzzles, load_submission
from dagstruct import dag
from collections import defaultdict
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
pid=sys.argv[1]; p=ps[pid]
S,T,rec,order=dag(p, load_submission('/home/user/kaggle-santa-2026/submissions/v16.csv')[pid])
print('starts',sorted(S),'n',len(order),'nT',len(T),'L bits',p.value_limit.bit_length(), 'Tbits', sorted(t.bit_length() for t in T))
cons=defaultdict(set)
for v,(op,x,y) in rec.items(): cons[x].add(v); cons[y].add(v)
N=int(sys.argv[2]) if len(sys.argv)>2 else 40
for v in order[:N]:
    op,x,y=rec[v]; print(f'{v.bit_length():3d}b', op, x.bit_length(), y.bit_length(), 'cons',len(cons[v]), '*T' if v in T else '')
