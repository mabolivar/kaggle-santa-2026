"""Does the learned helper choice make cooling better at equal time? prior_test.py JOBS IDS SECS PRIOR OUTDIR SEEDS DRAWS...   e.g. ... 41,42 1 4 16   (1 draw = uniform, today's rule)
Own builds only. Runs every arm with every seed on 4 threads, interleaved by seed; compares sizes of the value sets, paired by puzzle."""
import os, subprocess, sys
import numpy as np
from collections import defaultdict
jobs, idf, secs, prior, out, seeds = sys.argv[1:7]; arms = sys.argv[7:]; ids = {l.split()[0] for l in open(idf)}; os.makedirs(out, exist_ok=True); R = defaultdict(dict)
J, keep = [], False
for l in open(jobs):
    w = l.split()
    if w[0] == "J": keep = w[1] in ids; keep and J.append([w[1], w[4], []])
    elif keep: J[-1][2].append(l)
for s in seeds.split(","):
    for m in arms:
        a = f"{out}/m{m}_s{s}"
        with open(a + ".jobs", "w") as f:
            for i, n, q in J: f.write(f"J {i} {secs} {s} {n}\n"); f.writelines(q)
        if os.path.exists(a + ".out"): os.remove(a + ".out")
        env = dict(os.environ, GC_SUB="1"); env.update(GC_PRIOR=prior, GC_PRM=m) if m != "1" else None
        subprocess.run(["unshare", "-rn", "/home/user/wt3/dag/sub/anneal_prior", "--puzzles", "/home/user/kaggle-santa-2026/data/puzzles.csv", "--jobs", a + ".jobs", "--threads", "4", "--secs", secs, "--cyc", secs, "--rb", "0.5",
                        "--cfg", "/home/user/wt3/pub/cool/engine/anneal.cfg", "--ref", "1", "--out", a + ".out"], env=env, stdout=open(a + ".log", "w"), stderr=subprocess.STDOUT, check=True)
        for l in open(a + ".out"): w = l.split(); R[m][w[1], s] = int(w[4])
        print(f"seed {s} draws {m}: {len(R[m])} results so far, sum {sum(R[m].values())}", flush=True)
for m in arms:
    x = np.array([np.mean([R[m][i, s] - R[arms[0]][i, s] for s in seeds.split(",")]) for i in sorted(ids)]); print(f"draws {m} against {arms[0]}: {x.mean():+.2f} +- {x.std(ddof=1) / len(x) ** .5:.2f} per puzzle, better {(x < 0).sum()} worse {(x > 0).sum()}")
