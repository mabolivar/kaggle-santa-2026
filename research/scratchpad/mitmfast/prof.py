import sys, time, cProfile, pstats
sys.path.insert(0, '/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles
from santa.mitm_oracle import solve
from santa.verify import check_program
P = load_puzzles('/home/user/kaggle-santa-2026/data/practice_puzzles.csv')[::4]
idx = [int(a) for a in sys.argv[1:]]
pr = cProfile.Profile()
for i in idx:
    p = P[i]; st = {}
    t = time.perf_counter(); pr.enable()
    prog = solve(p, time_limit=150, stats=st)
    pr.disable()
    print(p.id, p.family, check_program(p, prog), round(time.perf_counter()-t,1), st, flush=True)
pstats.Stats(pr).sort_stats('tottime').print_stats(18)
