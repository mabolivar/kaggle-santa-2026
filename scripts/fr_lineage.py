"""Different-start test: value_lns from older public files, T s per (puzzle, start), 1 core.
Skips starts that share most helpers with the Dec 15 program. fr_lineage.py SECONDS OUT ID..."""
import glob, json, sys, time
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission
from santa.value_lns import improve
from santa.path_relinking import lift
from santa.verify import check_program
K = "/home/user/wt3/pub/kg/"
F = dict(nov20=glob.glob(K + "ds_goodpjw*/frontier_20nov.csv")[0], nov22=glob.glob(K + "ds_goodpjw*/frontier_22nov.csv")[0],
         leo20=K + "ds_leoprovorov_santa-2026-ice-and-fire-programs/snapshots/2026-11-20.csv")
T, out = float(sys.argv[1]), sys.argv[2]
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
D = load_submission("/home/user/wt3/pub/public_124833.csv"); S = {k: load_submission(f) for k, f in F.items()}
with open(out, "a") as f:
    for i in sys.argv[3:]:
        base = set(lift(P[i], D[i])[0]) - set(P[i].targets); seen = set()
        for k in S:
            pr = S[k].get(i)
            if pr is None: continue
            h = set(lift(P[i], pr)[0]) - set(P[i].targets); key = frozenset(h)
            r = dict(id=i, start=k, public=len(D[i]), before=check_program(P[i], pr), shared=round(len(h & base) / max(1, len(h)), 2))
            if key not in seen and T > 0:
                c = time.process_time(); r["after"] = check_program(P[i], improve(P[i], pr, time_limit=T, seed=1)); r["cpu"] = round(time.process_time() - c)
            seen.add(key); f.write(json.dumps(r) + "\n"); f.flush(); print(json.dumps(r), flush=True)
