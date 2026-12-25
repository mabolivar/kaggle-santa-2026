"""Can the network choose which build to cool? cool_start.py DATA.pkl K1.pkl K2.pkl SRC...  (dag_eval pickles of the same starts with two cooling seeds; arms in SRC order)
The network is trained without the tested puzzles. Everything is within puzzle."""
import pickle, sys
import numpy as np
sys.path[:0] = ["src", "scripts"]
import cool_data as C, cool_gnn as G
D = pickle.load(open(sys.argv[1], "rb"))["runs"]; E1, E2 = (pickle.load(open(f, "rb")) for f in sys.argv[2:4]); arms = [n for n, _ in E1["arms"]]; src = [C.read_src(f) for f in sys.argv[4:]]; ids = E1["ids"]
m = G.train([r for r in D if r["id"] not in set(ids)], 30, 3, 5); R = []
for i in ids:
    for s in src: X, E, t = C.features(C.P[i], s[i]); R.append(dict(X=X, E=E, target=t))
p = [1 / (1 + np.exp(-z)) for z in G.predict(m, R)]; sh = (len(ids), len(src)); go = np.array([(1 - q)[~r["target"]].sum() for q, r in zip(p, R)]).reshape(sh); raw = np.array([len(r["X"]) for r in R]).reshape(sh)
Y = np.array([[[e["res"][a, i][1] for e in (E1, E2)] for a in arms] for i in ids], float); y = Y.mean(2); w = lambda a: a - a.mean(1, keepdims=True); rng = np.random.default_rng(1)
for nm, x in (("start length", raw), ("expected waste", go), ("expected to stay", raw - go), ("other cooling seed", None)):
    a, b = (w(Y[:, :, 0]), w(Y[:, :, 1])) if x is None else (w(x), w(y)); c = np.corrcoef(a.ravel(), b.ravel())[0, 1]
    bs = [np.corrcoef(a[k].ravel(), b[k].ravel())[0, 1] for k in (rng.integers(len(ids), size=len(ids)) for _ in range(1000))]; t = "" if x is None else f" | choosing by it saves {(y.mean(1) - y[np.arange(len(ids)), x.argmin(1)]).mean():+.2f} +- {(y.mean(1) - y[np.arange(len(ids)), x.argmin(1)]).std() / len(ids) ** .5:.2f} per puzzle against a random build"
    print(f"{nm:20s} corr with cooled length {c:+.2f} ({np.percentile(bs, 5):+.2f} to {np.percentile(bs, 95):+.2f}){t}")
