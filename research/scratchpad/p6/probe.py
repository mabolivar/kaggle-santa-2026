import sys, time
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.p6_pulse_target import solve
ps = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4]
for idx in map(int, sys.argv[3].split(",")):
    p = ps[idx]
    for w in map(int, sys.argv[1].split(",")):
      for nb in map(int, sys.argv[2].split(",")):
        st = {}; t = time.time()
        prog = solve(p, time_limit=1000, node_budget=nb, width=w, compare_v2=False, stats=st)
        dt = time.time() - t
        print(p.id, p.family, "w", w, "nb", nb, len(prog), f"{dt:.2f}s", st, f"{st['nodes']/dt:.0f} n/s", flush=True)
