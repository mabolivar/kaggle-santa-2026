"""Baseline: unchanged value_lns from the public program (arm pub) and from ours (arm ours), T s each, 1 core."""
import json, sys, time
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.value_lns import improve
T = float(sys.argv[1]); out = sys.argv[2]
S = json.load(open("subsets/frontier.json"))["subset"]
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
src = dict(pub="/home/user/wt3/pub/public_124833.csv", ours="/home/user/wt3/fullpass/out/submission.csv")
for arm, f in src.items():
    sub = load_submission(f); res = {}
    for i in S:
        st = {}; c = time.process_time(); r = improve(P[i], sub[i], time_limit=T, stats=st); res[i] = r
        print(json.dumps(dict(arm=arm, id=i, before=len(sub[i]), after=len(r), cpu=round(time.process_time() - c, 1), stats={k: v for k, v in st.items() if isinstance(v, (int, float, str))})), flush=True)
    write_submission(f"{out}_{arm}.csv", res)
