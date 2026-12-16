import sys
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from dagstruct import dag
ps={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
pid=sys.argv[1]; p=ps[pid]
for name,path in [('v16','/home/user/kaggle-santa-2026/submissions/v16.csv'),('pub','../pubref/public_124833_reference_only.csv')]:
    S,T,rec,order=dag(p, load_submission(path)[pid])
    print(name, 'starts',sorted(S),'n',len(order))
    seg=[]
    for v in order:
        seg.append(v)
        if v in T:
            print(f'  T{v.bit_length():2d}b cost {len(seg):2d}: ' + ' '.join(f'{rec[u][0]}{u.bit_length()}' for u in seg))
            seg=[]
    if name=='v16' and len(sys.argv)>2:
        for v in order[:int(sys.argv[2])]:
            op,x,y=rec[v]; print('    ', v, '=', x, op, y, '*T' if v in T else '')
