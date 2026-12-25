"""Production run of new builds, resumable. dag_prod.py BEST.csv DIR WEIGHTS SECS FITSECS SEED LO HI [BATCH=32] [WIDTH=8] [BUILDS=1]
Per batch: BUILDS group searches of WIDTH states per puzzle (the shortest build is used), slow cooling, register fitter on every set that does not fit, replay, keep improvements in DIR/best.csv."""
import os, subprocess, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import score_submission
D = "/home/user/wt3/dag"; best, d, w, secs, fsecs, seed, lo, hi = sys.argv[1:9]; n, wid, reps = [int(x) for x in sys.argv[9:12]] + [32, 8, 1][len(sys.argv[9:12]):]
os.makedirs(d, exist_ok=True); cur = f"{d}/best.csv"; done = f"{d}/done"; P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv"); byid = {p.id: p for p in P}
if not os.path.exists(cur): write_submission(cur, load_submission(best))
S0 = load_submission(best); fin = set(open(done).read().split()) if os.path.exists(done) else set()
todo = [i for i in sorted(S0, key=lambda i: len(S0[i])) if int(lo) <= len(S0[i]) < int(hi) and i not in fin]
def sh(cmd, out, **e): subprocess.run(cmd, stdout=open(out, "w"), stderr=subprocess.DEVNULL, env=dict(os.environ, **e), check=True)
for k in range(0, len(todo), n):
    b = todo[k:k + n]; a = f"{d}/s{seed}_{b[0]}"
    open(a + ".txt", "w").writelines(" ".join(map(str, [p.id, p.value_limit, len(p.starting_values), *p.starting_values, len(p.targets), *p.targets])) + "\n" for p in map(byid.get, b))
    with open(a + ".src", "w") as f:
        for r in range(reps): subprocess.run([D + "/dagb", "beam", a + ".txt", w, "4", "0.2", seed if reps == 1 else str(int(seed) * 100 + r), str(wid), "3", "1.0"], stdout=f, stderr=subprocess.DEVNULL, check=True)
    sh([sys.executable, "scripts/dag_eval.py", a, secs, "4", f"n={a}.src"], a + ".log", IDS=a + ".txt", SEED=seed)
    open(a + ".sets", "w").writelines(" ".join([l.split()[1], *l.split()[3:]]) + "\n" for l in open(a + "_n.out") if l.startswith("V "))
    sh([D + "/fit48", a + ".txt", a + ".sets", "4", fsecs], a + ".fit")
    sh([sys.executable, "scripts/fit_check.py", a + ".fit", cur, a + "_fit.csv"], a + ".fitlog")
    subprocess.run([sys.executable, "scripts/dag_merge.py", cur, cur + ".tmp", a + ".pkl", a + "_fit.csv"], check=True); os.replace(cur + ".tmp", cur)
    open(done, "a").write("\n".join(b) + "\n"); print(k + len(b), "of", len(todo), "total", score_submission(P, load_submission(cur)), flush=True)
