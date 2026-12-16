import sys, time, json
sys.path.insert(0,'src')
from santa.io import load_puzzles
from santa import split_beam_la as la
P={p.id:p for p in load_puzzles('data/puzzles.csv')}
p=P[sys.argv[1]]; kw=eval(sys.argv[2])
t0=time.time(); st={}
prog=la.solve_la(p, stats=st, **kw)
print(p.id, kw, len(prog), round(time.time()-t0,1), st)
