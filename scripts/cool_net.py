"""Can value survival be predicted on unseen puzzles? Five folds by puzzle. cool_net.py DATA.pkl [EPOCHS=30] [MODEL.pkl: also fit on everything and save]
Compares single numbers, logistic regression, boosted trees and a graph network (3 rounds of messages along operand and user edges). Score: AUC within each run, non-target values only."""
import pickle, sys, zlib
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); R, NM = D["runs"], D["names"]; EP = int(sys.argv[2]) if len(sys.argv) > 2 else 30
fold = np.array([zlib.crc32(r["id"].encode()) % 5 for r in R]); mu = np.concatenate([r["X"] for r in R]); sd = mu.std(0) + 1e-6; mu = mu.mean(0); Z = [(r["X"] - mu) / sd for r in R]
def auc(s, y):
    if y.all() or not y.any(): return np.nan
    o = np.argsort(np.argsort(s + 1e-9 * np.random.default_rng(0).random(len(s)))); n = y.sum(); return (o[y].sum() - n * (n - 1) / 2) / (n * (len(y) - n))
def score(S): return np.array([auc(s[~r["target"]], r["y"][~r["target"]]) for s, r in zip(S, R)])
def show(n, a, b=None):
    ids = sorted({r["id"] for r in R}); m = lambda q: np.array([np.nanmean([q[k] for k in range(len(R)) if R[k]["id"] == i]) for i in ids]); x = m(a); x = x[~np.isnan(x)]
    t = f"{n:22s} AUC {x.mean():.3f} +- {x.std() / len(x) ** .5:.3f}"
    if b is not None: d = m(a) - m(b); d = d[~np.isnan(d)]; t += f" | against trees {d.mean():+.3f} +- {d.std() / len(d) ** .5:.3f}"
    print(t, flush=True)

import lightgbm as lgb
from scipy.optimize import minimize
def flat(I): return np.concatenate([Z[k][~R[k]["target"]] for k in I]), np.concatenate([R[k]["y"][~R[k]["target"]] for k in I]).astype(float)
lr, tr = [None] * len(R), [None] * len(R)
for f in range(5):
    a, b = np.where(fold != f)[0], np.where(fold == f)[0]; X, y = flat(a); X1 = np.c_[X, np.ones(len(X))]
    nll = lambda w: (np.logaddexp(0, X1 @ w) - y * (X1 @ w)).mean() + 1e-3 * w @ w; gr = lambda w: X1.T @ (1 / (1 + np.exp(-X1 @ w)) - y) / len(y) + 2e-3 * w
    w = minimize(nll, np.zeros(X1.shape[1]), jac=gr, method="L-BFGS-B").x
    m = lgb.train(dict(objective="binary", learning_rate=.05, num_leaves=15, min_data_in_leaf=100, feature_fraction=.7, bagging_fraction=.7, bagging_freq=1, verbose=-1, num_threads=1, seed=1), lgb.Dataset(X, y), 200)
    for k in b: lr[k] = Z[k] @ w[:-1]; tr[k] = m.predict(Z[k], num_threads=1)
one = sorted(((np.nanmean(score([s * z[:, j] for z in Z])), s, j) for j in range(len(NM)) for s in (1, -1)), reverse=True)[:4]
print("best single numbers:", ", ".join(f"{'+' if s > 0 else '-'}{NM[j]} {a:.3f}" for a, s, j in one)); T = score(tr); show("logistic", score(lr), T); show("trees", T)

sys.path[:0] = ["scripts"]
import cool_gnn as G
gn = [None] * len(R)
for f in range(5):
    a, b = np.where(fold != f)[0], np.where(fold == f)[0]; q = G.predict(G.train([R[k] for k in a], EP, 2, f), [R[k] for k in b])
    for k, z in zip(b, q): gn[k] = z
g = score(gn); show("graph network", g, T); mix = [np.argsort(np.argsort(x)) + np.argsort(np.argsort(y)) for x, y in zip(gn, tr)]; show("network + trees", score(mix), T)
if len(sys.argv) > 3: pickle.dump(G.train(R, EP, 3, 9), open(sys.argv[3], "wb")); print("saved", sys.argv[3])
