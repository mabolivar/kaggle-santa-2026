"""Slow cooling with the public engine (fleongg, Apache 2.0; source and binary kept outside git), no network, every result replayed.
fr_cool.py START.csv OUTPREFIX SECS SEEDS(comma) THREADS IDS(comma|subset)   -> OUTPREFIX.csv (best valid per puzzle), .log"""
import json, os, subprocess, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
E = "/home/user/wt3/pub/cool"; PUZ = "/home/user/kaggle-santa-2026/data/puzzles.csv"; REF = os.environ.get("FR_REF", "/home/user/wt3/pub/merged_live.csv")
start, pre, secs, seeds, thr, ids = sys.argv[1:7]
ids = json.load(open("subsets/frontier.json"))["subset"] if ids == "subset" else ids.split(",")
P = {p.id: p for p in load_puzzles(PUZ)}; S = load_submission(start); N = load_submission(REF)
with open(pre + ".jobs", "w") as f:
    for s in seeds.split(","):
        for i in ids:
            f.write(f"J {i} {secs} {s} {len(S[i])}\n"); f.writelines(f"{o} {a} {b} {d}\n" for o, a, b, d in S[i])
if os.path.exists(pre + ".out"): os.remove(pre + ".out")
with open(pre + ".log", "w") as lg:
    subprocess.run(["unshare", "-rn", E + "/anneal", "--puzzles", PUZ, "--best", REF, "--jobs", pre + ".jobs", "--threads", thr, "--secs", secs, "--cyc", secs,
                    "--rb", "0.5", *os.environ.get("FR_EXTRA", "").split(), "--cfg", os.environ.get("FR_CFG", E + "/engine/anneal.cfg"), "--out", pre + ".out"], stdout=lg, stderr=subprocess.STDOUT, check=True)
R, cur = {i: [] for i in ids}, None
for l in open(pre + ".out"):
    w = l.split()
    if w[0] == "R": cur = []; R[w[1]].append(cur)
    elif w[0] == "V": cur = None
    elif cur is not None: cur.append([w[0], *map(int, w[1:4])])
B = {}; t = [0, 0, 0, 0]
for i in ids:
    L = sorted(check_program(P[i], q) for q in R[i]); B[i] = min(R[i] + [S[i]], key=len)
    d = set(); row = (len(S[i]), len(B[i]), len(N[i])); t = [t[0] + row[0], t[1] + row[1], t[2] + row[2], t[3] + max(0, row[2] - row[1])]
    print(i, "start", row[0], "cooled", L, "best public now", row[2], "NEW BEST" if row[1] < row[2] else "")
write_submission(pre + ".csv", B); print("TOTAL start %d cooled %d public %d | writes below public %d" % tuple(t))
