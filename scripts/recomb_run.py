"""recomb_run.py PUZZLE ARM SECONDS [SEED]: ARM = union | ponly. Writes json line to pub/recomb/."""
import sys, json, time
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import recomb
D = "/home/user/wt3/pub/"; K = "/home/user/kaggle-santa-2026/submissions/"
pid, arm, secs = sys.argv[1], sys.argv[2], float(sys.argv[3]); seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
p = P[pid]
base = load_submission(D + "public_124833.csv")[pid]
others = []
if arm == "union":
    for f in [D.replace("pub/", "fullpass/out/submission.csv")] + [K + n + ".csv" for n in
              "v17 detlns_dagger2 detlns_vr128 bd_search mitm_fast star_match".split()]:
        others.append(load_submission(f)[pid])
t = time.process_time()
A, rec, H = recomb.build_pool(p, [base] + others, base)
nrec = sum(len(v) for v in rec.values())
Pv = recomb.values_of(p, base)
touch = sum(len(rec.get(v, ())) for v in Pv)
print(pid, arm, "pool", len(A), "onestep", len(H), "recipes", nrec, "recipes_for_P_values", touch, "build_cpu", round(time.process_time() - t, 1), flush=True)
b0 = check_program(p, base)
prog, c, st = recomb.lns(p, base, rec, A, secs, seed, log=lambda s: print(s, flush=True))
print(pid, arm, b0, "->", c, st, flush=True)
json.dump({"id": pid, "arm": arm, "before": b0, "after": c, "stats": st, "program": prog}, open(f"{D}recomb/{pid}_{arm}_{seed}.json", "w"))
