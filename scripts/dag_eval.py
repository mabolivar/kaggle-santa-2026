"""Cool raw value sets from any builder and compare. No register limit on the start; every result must fit 48 registers and is replayed.
dag_eval.py OUTPREFIX SECS THREADS NAME=FILE ...   FILE: a submission CSV, or builder output (id seed length sec | op a b v ...), best build per puzzle.
IDS=file (first column) limits the puzzles. Prints start size and cooled length per band, paired against the first arm."""
import os, pickle, re, subprocess, sys
sys.path[:0] = ["src"]
from santa.io import load_puzzles, load_submission, write_submission
from santa.path_relinking import lift
from santa.verify import check_program
E = "/home/user/wt3/pub/cool"; PUZ = "/home/user/kaggle-santa-2026/data/puzzles.csv"
pre, secs, thr = sys.argv[1:4]; P = {p.id: p for p in load_puzzles(PUZ)}; own = load_submission("/home/user/wt3/own/own_v26.csv")
ids = [l.split()[0] for l in open(os.environ["IDS"])]

def read(f):
    if f.endswith(".csv"):
        S = load_submission(f); out = {}
        for i in ids: d, pos = lift(P[i], S[i]); out[i] = [(d[v][0], d[v][1], d[v][2], v) for v in sorted(d, key=pos.get)]
        return out
    out = {}
    for l in open(f):
        w = l.split()
        if "|" not in l or w[2] == "FAIL" or w[0] not in ids: continue
        w = w[5:]; q = [(w[k], int(w[k + 1]), int(w[k + 2]), int(w[k + 3])) for k in range(0, len(w) - 3, 4)]
        i = l.split()[0]
        if i not in out or len(q) < len(out[i]): out[i] = q
    return out

def to_regs(p, steps):   # one register per value
    r = {v: k for k, v in enumerate(p.starting_values)}; n = len(p.starting_values); out = []; f = {"+": int.__add__, "-": int.__sub__, "*": int.__mul__, "/": int.__floordiv__}
    for op, a, b, v in steps:
        assert f[op](a, b) == v and (op != "/" or a % b == 0) and 0 < v <= p.value_limit, (p.id, op, a, b, v)
        out.append((op, r[a], r[b], n)); r.setdefault(v, n); n += 1
    assert all(t in r for t in p.targets), p.id
    return out

arms = [a.split("=") for a in sys.argv[4:]]; X = {n: read(f) for n, f in arms}; ids = [i for i in ids if all(i in X[n] for n in X)]
ids.sort(key=lambda i: -len(own[i])); seed = os.environ.get("SEED", "1"); RES = {}; PROG = {}
for n, _ in arms:            # one engine run per arm: its output does not name the seed
    a = f"{pre}_{n}"
    with open(a + ".jobs", "w") as f:
        for i in ids: q = to_regs(P[i], X[n][i]); f.write(f"J {i} {secs} {seed} {len(q)}\n"); f.writelines(f"{o} {x} {y} {d}\n" for o, x, y, d in q)
    reuse = os.path.exists(a + ".done") and open(a + ".done").read() == open(a + ".jobs").read()      # same jobs already cooled
    if not reuse and os.path.exists(a + ".out"): os.remove(a + ".out")
    if not reuse:
      with open(a + ".log", "w") as lg:
        subprocess.run(["unshare", "-rn", E + "/anneal_union", "--puzzles", PUZ, "--best", "/home/user/wt3/own/own_v26.csv", "--jobs", a + ".jobs", "--threads", thr, "--secs", secs, "--cyc", secs,
                        "--rb", "0.5", "--repair", "10", "--cfg", E + "/engine/anneal.cfg", "--out", a + ".out"], stdout=lg, stderr=subprocess.STDOUT, check=True)
      open(a + ".done", "w").write(open(a + ".jobs").read())
    cur = None; pid = None
    for l in open(a + ".out"):
        w = l.split()
        if w[0] == "R": cur = []; pid = w[1]; PROG[n, pid] = cur
        elif w[0] == "V": cur = None
        elif cur is not None: cur.append((w[0], *map(int, w[1:4])))
    for m in re.finditer(r"(scored_\d+) start (\d+) end (\d+) best \d+ \| cyc \d+ ends (\d+)", open(a + ".log").read()): RES[n, m[1]] = (int(m[2]), min(int(m[3]), int(m[4])))
fit = {}
for (n, i), q in PROG.items():
    try: fit[n, i] = check_program(P[i], q)
    except Exception as e: print("invalid", n, i, e)
pickle.dump(dict(arms=arms, ids=ids, res=RES, fit=fit, prog=PROG), open(pre + ".pkl", "wb"))
b = arms[0][0]; bad = 0
for nm, f in (("<130", lambda v: v < 130), ("130-189", lambda v: 130 <= v < 190), ("190+", lambda v: v >= 190), ("all", lambda v: True)):
    K = [i for i in ids if f(len(own[i])) and all((n, i) in RES for n, _ in arms)]
    if not K: continue
    print(f"{nm}: {len(K)} puzzles, our best so far {sum(len(own[i]) for i in K)}")
    for n, _ in arms:
        d = [RES[n, i][1] - RES[b, i][1] for i in K]; m = sum(d) / len(d); se = (sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / len(d)) ** .5
        print(f"   {n:10s} start {sum(RES[n, i][0] for i in K)} cooled set {sum(RES[n, i][1] for i in K)} | per puzzle vs {b} {m:+.2f} +- {se:.2f}, W/L {sum(x < 0 for x in d)}/{sum(x > 0 for x in d)} | fits 48 registers {sum((n, i) in fit for i in K)}, below our best {sum((n, i) in fit and fit[n, i] < len(own[i]) for i in K)}")
