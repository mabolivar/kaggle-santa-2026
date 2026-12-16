import sys, time
sys.path.insert(0, "src")
from santa.io import load_puzzles
from santa.p3_backward_budget import solve
ps = load_puzzles("data/practice_puzzles.csv")[::4]
for p in ps[:50:5]:
    st = {}
    t=time.perf_counter(); prog = solve(p, K=4, time_limit=4.0, compare_v2=False, stats=st)
    print(p.id, p.family, len(prog), round(time.perf_counter()-t,2), len(p.targets), st)
