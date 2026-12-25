"""Per-value labels from cooling: which values of a build survive. cool_data.py OUT.pkl SRC:COOLED ...   SRC = builder output, COOLED = engine .out (R or V results).
Sealed ids, the frontier holdout and practice_0023 are always dropped; ids in files named by SKIP (space separated) too."""
import json, os, pickle, sys
import numpy as np
from math import log2
sys.path[:0] = ["src", "scripts"]
from santa.io import load_puzzles
from santa.path_relinking import lift
import fwd_pulse_gate as g
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
bad = set(g.sealed_ids()) | set(json.load(open("subsets/frontier.json"))["holdout"]) | {"practice_0023"}
for f in os.environ.get("SKIP", "").split(): bad |= {l.split()[0] for l in open(f)}

def read_src(f):
    out = {}
    for l in open(f):
        w = l.split()
        if "|" in l and w[2] != "FAIL": q = w[5:]; out[w[0]] = [(q[k], int(q[k + 1]), int(q[k + 2]), int(q[k + 3])) for k in range(0, len(q) - 3, 4)]
    return out

def read_cooled(f):
    prog, V, cur = {}, {}, None
    for l in open(f):
        w = l.split()
        if w[0] == "R": cur = prog[w[1]] = []
        elif w[0] == "V": cur = None; V[w[1]] = set(map(int, w[3:]))
        elif cur is not None: cur.append((w[0], *map(int, w[1:4])))
    for i, q in prog.items(): V[i] = set(lift(P[i], q)[0])
    return V

NAMES = "log rel target nuse depth add sub mul div pow2 pow3 pow5 altdef altuse tdiv tnear1 tnear nearest gaptop uselog isuseT ownlog chain".split()
def features(p, steps):
    """One row per built value, in build order, from the numbers and the program graph."""
    v = [s[3] for s in steps]; st = list(dict.fromkeys(p.starting_values)); A = st + v; S = set(A); T = set(p.targets); L = log2(p.value_limit); idx = {x: k for k, x in enumerate(v)}
    use = {x: [] for x in A}; dep = {x: 0 for x in st}
    for o, a, b, d in steps: use[a].append(d); b != a and use[b].append(d); dep[d] = max(dep[a], dep[b]) + 1
    tl = np.array([log2(t) for t in T]); X = []; lgA = np.sort([log2(x) for x in A])
    for k, (o, a, b, d) in enumerate(steps):
        ad = au = 0
        for x in A:
            if x == d: continue
            if d > x and (d - x) in S: ad += 1
            if (d + x) in S: ad += 1; au += 1
            if d > x and d - x in S: au += 1
            if x > 1 and d % x == 0 and d // x in S: ad += 1
            if d > 1 and x % d == 0 and x // d in S: au += 1
            if x > 1 and d > 1 and d * x in S: au += 1; ad += 1
        pw = lambda q: next(c for c in range(99) if d % q ** (c + 1)); l = log2(d); u = use[d]
        X.append([l, l / L, d in T, len(u), dep[d], *(o == c for c in "+-*/"), pw(2), pw(3), pw(5), ad / 2, au, sum(t % d == 0 for t in T) if d > 1 else 0, sum(abs(t - d) <= 3 for t in T),
                  sum((t - x) == d or (t + x) == d for t in T for x in st), float(np.abs(tl - l).min()), float(tl.max() - l), max([log2(x) for x in u], default=0) - l, sum(x in T for x in u), log2(max(a, b)) - l, len(u) == 1 and d not in T])
    X = np.array(X, float); X[:, 12:14] = np.log1p(X[:, 12:14])
    E = [(idx[a], idx[d]) for o, a, b, d in steps for a in {a, b} if a in idx]
    return X, np.array(E, int).reshape(-1, 2), np.array([x in T for x in v])

if __name__ == "__main__":
    R = []
    for a in sys.argv[2:]:
        s, c = a.split(":"); src, V = read_src(s), read_cooled(c)
        for i in src:
            if i in bad or i not in V: continue
            X, E, t = features(P[i], src[i]); y = np.array([x[3] in V[i] for x in src[i]]); assert y[t].all(), i
            R.append(dict(id=i, run=s, X=X, E=E, target=t, y=y, vals=[x[3] for x in src[i]], raw=len(src[i]), cooled=len(V[i] - set(P[i].starting_values))))
    pickle.dump(dict(names=NAMES, runs=R), open(sys.argv[1], "wb")); f = [r["y"][~r["target"]].mean() for r in R]
    print(len(R), "runs", len({r["id"] for r in R}), "puzzles", sum((~r["target"]).sum() for r in R), "labels, survive %.0f%%" % (100 * np.mean(f)), "sizes", sum(r["raw"] for r in R), "->", sum(r["cooled"] for r in R))
