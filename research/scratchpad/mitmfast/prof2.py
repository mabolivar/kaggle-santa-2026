import sys, time, cProfile, pstats
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.mitm_fast import FastMitmOracle, warmup
warmup()
from santa.mitm_oracle import PoolMachine
from santa.io import load_puzzles
from santa.solver import Planner
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
p = P[int(sys.argv[1])]; L=p.value_limit
m = PoolMachine(p)
while len(m.values) < 40 and m.remaining:
    t = min(m.remaining); m.emit_tree(Planner(m.values, L, budget=300).plan(t))
pool = sorted(m.values)[:40]; rem = sorted(m.remaining)
b = FastMitmOracle(pool, L)
pr=cProfile.Profile(); pr.enable()
for t in rem: b.plan(t, 60)
pr.disable(); print(b.stats)
pstats.Stats(pr).sort_stats('tottime').print_stats(12)
