"""Union start: load the values of two programs at once into the public slow-cooling engine (fleongg, Apache 2.0) and cool.
Only change to our copy: the start replay accepts 4096 registers (gcg_union.cpp); results still use 48 and are replayed here.
fr_union.py A.csv B.csv[,B2.csv..] OUTPREFIX SECS SEEDS THREADS IDS   (B = shortest of the B files per puzzle; REF = best_with_ours.csv)"""
import json, os, subprocess, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.path_relinking import lift
from santa.verify import check_program
E = "/home/user/wt3/pub/cool"; PUZ = "/home/user/kaggle-santa-2026/data/puzzles.csv"; REF = "/home/user/wt3/pub/best_with_ours.csv"
a, b, pre, secs, seeds, thr, ids = sys.argv[1:8]; ids = ids.split(",")
P = {p.id: p for p in load_puzzles(PUZ)}; A = load_submission(a); Bs = [load_submission(f) for f in b.split(",")]; N = load_submission(REF); U = {}
def ssa(p, progs):
    """concatenate programs, one fresh register per new value"""
    reg = {}
    for k, v in enumerate(p.starting_values): reg.setdefault(v, k)
    n = len(p.starting_values); out = []
    for q in progs:
        cur = dict(enumerate(p.starting_values))
        for o, i, j, d in q:
            x, y = cur[i], cur[j]; r = x + y if o == "+" else x - y if o == "-" else x * y if o == "*" else x // y
            if r not in reg: out.append((o, reg[x], reg[y], n)); reg[r] = n; n += 1
            cur[d] = r
    return out
with open(pre + ".jobs", "w") as f:
    for i in ids: U[i] = (A[i], min((B[i] for B in Bs if i in B), key=len))
    for s in seeds.split(","):
        for i in ids:
            q = ssa(P[i], U[i]); f.write(f"J {i} {secs} {s} {len(q)}\n"); f.writelines("%s %d %d %d\n" % t for t in q)
if os.path.exists(pre + ".out"): os.remove(pre + ".out")
with open(pre + ".log", "w") as lg:
    subprocess.run(["unshare", "-rn", E + "/anneal_union", "--puzzles", PUZ, "--best", REF, "--jobs", pre + ".jobs", "--threads", thr, "--secs", secs, "--cyc", secs,
                    "--rb", "0.5", "--cfg", E + "/engine/anneal.cfg", "--out", pre + ".out"], stdout=lg, stderr=subprocess.STDOUT, check=True)
R, cur = {i: [] for i in ids}, None
for l in open(pre + ".out"):
    w = l.split()
    if w[0] == "R": cur = []; R[w[1]].append(cur)
    elif w[0] == "V": cur = None
    elif cur is not None: cur.append([w[0], *map(int, w[1:4])])
Z = {}
for i in ids:
    H = lambda q: set(lift(P[i], q)[0]) - set(P[i].targets); L = sorted(check_program(P[i], q) for q in R[i]); s = ""
    if R[i]:
        q = min(R[i], key=len); Z[i] = q; h = H(q); s = "from A %.2f from B %.2f" % (len(h & H(U[i][0])) / len(h), len(h & H(U[i][1])) / len(h))
    print(i, "A", len(U[i][0]), "B", len(U[i][1]), "cooled", L, s, "best", len(N[i]), "NEW BEST" if L and L[0] < len(N[i]) else "", flush=True)
write_submission(pre + ".csv", Z)
