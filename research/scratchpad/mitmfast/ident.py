import sys, time
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
import numpy as np
t=time.perf_counter()
from santa.mitm_fast import FastMitmOracle, warmup
warmup(); print('compile/warm', round(time.perf_counter()-t,1))
from santa.mitm_oracle import MitmOracle, PoolMachine
from santa.io import load_puzzles
from santa.solver import Planner
from santa.cheapest_next import tree_cost
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
import random
for i in [int(a) for a in sys.argv[1:]]:
    p = P[i]; L=p.value_limit
    # pool: run v2-ish: Planner chain until 40 values
    m = PoolMachine(p)
    if max(p.starting_values) < 2: m.emit('+', p.starting_values[0], p.starting_values[0], set())
    while len(m.values) < 40 and m.remaining:
        t = min(m.remaining); m.emit_tree(Planner(m.values, L, budget=300).plan(t))
    pool = sorted(m.values)[:40]; rem = sorted(m.remaining)
    lv = 3
    t0=time.perf_counter(); a = MitmOracle(pool, L, levels=lv); ta=time.perf_counter()-t0
    t0=time.perf_counter(); b = FastMitmOracle(pool, L, levels=lv); tb=time.perf_counter()-t0
    print(p.id, a.sizes, 'build', round(ta,2), round(tb,2), 'eq', all(np.array_equal(x,y) for x,y in zip(a.F,b.F)) and len(a.F)==len(b.F))
    ra=[];rb=[]
    t0=time.perf_counter()
    for t in rem: ra.append(a.plan(t, 60))
    ta=time.perf_counter()-t0; t0=time.perf_counter()
    for t in rem: rb.append(b.plan(t, 60))
    tb=time.perf_counter()-t0
    print('  plan', round(ta,2), round(tb,2), 'same', ra==rb, [x and x[0] for x in rb])
