"""Make value bonuses for the builder from several builds of the same puzzle. cool_steer.py PUZ.txt OUTDIR/NAME BETA [MODEL.pkl] SRC...
Writes NAME_net.hints (network: average survival chance) and NAME_freq.hints (no learning: share of builds that contain the value), scaled so both spend the same total bonus per puzzle,
and NAME_pick.src: the build with the fewest expected values after cooling."""
import pickle, sys
import numpy as np
sys.path[:0] = ["src", "scripts"]
import cool_data as C, cool_gnn as G
out, beta, cap, model = sys.argv[2], float(sys.argv[3]), max(1.5, float(sys.argv[3])), pickle.load(open(sys.argv[4], "rb")); src = [C.read_src(f) for f in sys.argv[5:]]; ids = [l.split()[0] for l in open(sys.argv[1])]; R = []
for i in ids:
    for k, s in enumerate(src):
        if i in s: X, E, t = C.features(C.P[i], s[i]); R.append(dict(id=i, k=k, X=X, E=E, target=t, vals=[x[3] for x in s[i]]))
Z = G.predict(model, R); fn, ff, fp = (open(f"{out}_{n}", "w") for n in ("net.hints", "freq.hints", "pick.src")); lines = [{l.split()[0]: l for l in open(f)} for f in sys.argv[5:]]
for i in ids:
    net, cnt, best = {}, {}, None; m = sum(r["id"] == i for r in R)
    for r, z in zip(R, Z):
        if r["id"] != i: continue
        p = 1 / (1 + np.exp(-z)); waste = (1 - p)[~r["target"]].sum(); e = len(p) - waste   # values expected to stay
        if best is None or e + 0.5 * waste < best[0]: best = (e + 0.5 * waste, r["k"])
        for v, q, t in zip(r["vals"], p, r["target"]):
            if not t: net[v] = net.get(v, 0) + q / m; cnt[v] = cnt.get(v, 0) + 1 / m
    if best is None: continue
    k = sum(cnt.values()) / max(1e-9, sum(net.values()))
    for f, d, a in ((fn, net, k), (ff, cnt, 1)): f.write(i + " " + " ".join(f"{v} {min(cap, beta * a * q):.3f}" for v, q in d.items()) + "\n")
    fp.write(lines[best[1]][i])
