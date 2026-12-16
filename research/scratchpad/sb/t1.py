import sys, time
sys.path.insert(0,'src')
from santa.io import *
from santa import split_beam as sb
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
v=load_submission('submissions/v16.csv')
kw=eval(sys.argv[2]) if len(sys.argv)>2 else {}
for pid in sys.argv[1].split(','):
    t0=time.time(); st={}
    prog=sb.solve(P[pid], stats=st, **kw)
    print(pid, len(prog), 'v16', len(v[pid]), st, round(time.time()-t0,1), flush=True)
