"""value_lns baseline: triwalk_baseline.py START.csv OUT.csv ID,ID.. SECONDS. One process, CPU-time-bounded by wall (single core)."""
import sys, json, time
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
from santa import value_lns
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
S = load_submission(sys.argv[1]); res = {}
for i in sys.argv[3].split(","):
    t = time.process_time(); b = check_program(P[i], S[i])
    out = value_lns.improve(P[i], S[i], time_limit=float(sys.argv[4]), seed=1)
    a = check_program(P[i], out); res[i] = out; write_submission(sys.argv[2], res)
    print(json.dumps({"id": i, "before": b, "after": a, "cpu": round(time.process_time() - t, 1)}), flush=True)
