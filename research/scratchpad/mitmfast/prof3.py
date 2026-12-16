import sys, time, collections
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
import santa.mitm_fast as mf
mf.warmup()
from santa.mitm_oracle import PoolMachine
from santa.io import load_puzzles
from santa.solver import Planner
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
p = P[int(sys.argv[1])]; L=p.value_limit
m = PoolMachine(p)
while len(m.values) < 40 and m.remaining:
    t = min(m.remaining); m.emit_tree(Planner(m.values, L, budget=300).plan(t))
pool = sorted(m.values)[:40]; rem = sorted(m.remaining)
b = mf.FastMitmOracle(pool, L)
T=collections.Counter(); N=collections.Counter(); C=collections.Counter()
orig=b._split_pair
def sp(t,i,j,hits,cap=mf._INF):
    t0=time.perf_counter(); orig(t,i,j,hits,cap); T[(i,j,cap<mf._INF)]+=time.perf_counter()-t0; N[(i,j,cap<mf._INF)]+=1
b._split_pair=sp
for t in rem: b.plan(t, 60)
for k in sorted(T): print(k, N[k], round(T[k],3))
