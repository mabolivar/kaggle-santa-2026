"""Long-walk test: unchanged value_lns on one puzzle from the 124,833 public start, 1 core. fr_long.py ID SECONDS SEED OUT"""
import json, sys, time
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission
from santa.value_lns import improve
from santa.verify import check_program
pid, T, seed, out = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}[pid]
cur = load_submission("/home/user/wt3/pub/public_124833.csv")[pid]
t0 = time.process_time(); k = 0
with open(out, "w") as f:
    while time.process_time() - t0 < T:   # independent restarts of 600 s from the best so far
        r = improve(P, cur, time_limit=min(600.0, T - (time.process_time() - t0) + 1), seed=seed + 1000 * k); k += 1
        if len(r) <= len(cur): cur = r
        f.write(json.dumps(dict(id=pid, seed=seed, cpu=round(time.process_time() - t0), len=check_program(P, cur))) + "\n"); f.flush()
