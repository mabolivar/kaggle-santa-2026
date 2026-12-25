"""Where does the builder lose writes? Stop a program after a part of its steps, finish it with the solver and with the builder, and compare.
tail_test.py OUTPREFIX IDS SECS SEED NAME=FILE...   FILE: submission CSV or builder output (shortest build per puzzle). Own programs only.
Subtask ids are "id@name@percent left". Prints the mean number of values left in the original, found by the solver, and found by the builder (shortest of 4 searches)."""
import os, subprocess, sys
import numpy as np
sys.path[:0] = ["src", "scripts"]
from santa.io import load_puzzles, load_submission
from santa.path_relinking import lift
from win_cool import CFG, E, rebuild, subtask
D = "/home/user/wt3/dag/"; pre, idf, secs, seed = sys.argv[1:5]; P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}; ids = [l.split()[0] for l in open(idf)]; LEFT = (25, 50, 75, 100)
def read(f):
    if f.endswith(".csv"):
        S = load_submission(f); o = {}
        for i in ids: d, pos = lift(P[i], S[i]); o[i] = (sorted(d, key=pos.get), d)
        return o
    o = {}
    for l in open(f):
        w = l.split(); i = w[0]
        if "|" not in l or i not in ids: continue
        q = [(w[k], int(w[k + 1]), int(w[k + 2]), int(w[k + 3])) for k in range(5, len(w) - 3, 4)]
        if i not in o or len(q) < len(o[i][0]): o[i] = ([x[3] for x in q], {x[3]: x[:3] for x in q})
    return o
orig = {}; f1, f2, f3, fo = pre + ".puz", pre + ".jobs", pre + ".txt", pre + ".out"
if os.path.exists(fo): os.remove(fo)
with open(f1, "w") as f, open(f2, "w") as g, open(f3, "w") as h:
    f.write("id,starting_values,targets,value_limit,registers\n")
    for nf in sys.argv[5:]:
        n, src = nf.split("=")
        for i, (o, d) in read(src).items():
            o = rebuild(P[i], o, d); L = P[i].value_limit
            for z in LEFT:
                a = len(o) - round(z / 100 * len(o)); st, tg = subtask(P[i], o, d, a, len(o)); k = f"{i}@{n}@{z}"; orig[k] = len(o) - a
                f.write(f'{k},"{st}","{tg}",{L},48\n'); g.write(f"J {k} {secs} {seed} {len(o) - a}\n"); ix = {v: j for j, v in enumerate(st)}
                for v in o[a:]: q, x, y = d[v]; g.write(f"{q} {ix[x]} {ix[y]} {len(ix)}\n"); ix[v] = len(ix)
                h.write(" ".join(map(str, [k, L, len(st), *st, len(tg), *tg])) + "\n")
subprocess.run(["unshare", "-rn", E, "--puzzles", f1, "--jobs", f2, "--threads", "4", "--secs", secs, "--cyc", secs, "--rb", "0.5", "--cfg", CFG, "--ref", "1", "--out", fo], env=dict(os.environ, GC_SUB="1"), stdout=open(pre + ".elog", "w"), stderr=subprocess.STDOUT, check=True)
sol = {l.split()[1]: int(l.split()[4]) for l in open(fo)}; bld = {}
for s in range(4):
    for l in subprocess.run([D + "dagb_h", "beam", f3, D + "w_es1", "4", "0.2", str(701 + s), "8", "3", "1.0"], capture_output=True, text=True).stdout.splitlines():
        w = l.split()
        if "|" in l and w[2] != "FAIL": bld[w[0]] = min(bld.get(w[0], 9999), int(w[2]))
print("source, % left, puzzles | left in the original, solver, builder | builder - solver per puzzle, per 100 values")
for nf in sys.argv[5:]:
    n = nf.split("=")[0]
    for z in LEFT:
        K = [k for k in orig if k.endswith(f"@{n}@{z}") and k in sol and k in bld]; a = np.array([[orig[k], sol[k], bld[k]] for k in K], float); x = a[:, 2] - a[:, 1]
        print(f"{n:8s} {z:4d} {len(K):3d} | {a[:, 0].mean():6.1f} {a[:, 1].mean():6.1f} {a[:, 2].mean():6.1f} | {x.mean():+6.2f} +- {x.std(ddof=1) / len(x) ** .5:.2f}, {100 * x.sum() / a[:, 1].sum():.1f}")
