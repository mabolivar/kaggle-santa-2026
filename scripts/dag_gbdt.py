"""Can a non-linear model predict better choices than the search cost alone? Offline check by puzzle split. dag_gbdt.py LABELS..."""
import sys, zlib
import numpy as np, lightgbm as lgb
sys.path.insert(0, "scripts")
from dag_train import load
D = load(sys.argv[1:]); fold = lambda p: zlib.crc32(p.encode()) % 5
def table(X):
    A, y, g = [], [], []
    for p, L, c, f in X:
        k = len(L); r = c - c.min(); m = f.mean(0); A.append(np.column_stack([r, np.argsort(np.argsort(c)), f, f - m, np.full(k, k), np.full(k, c.min())])); y.append(np.clip(L - np.median(L), -4, 4)); g.append(k)
    return np.vstack(A), np.concatenate(y), g
res = {m: [] for m in ("reg", "rank", "reg-margin")}
for k in range(5):
    a, b = [d for d in D if fold(d[0]) != k], [d for d in D if fold(d[0]) == k]; X, y, g = table(a); Z, _, h = table(b); pr = {}
    kw = dict(num_leaves=31, learning_rate=0.04, min_data_in_leaf=200, feature_fraction=0.6, bagging_fraction=0.7, bagging_freq=1, lambda_l2=5, verbose=-1, num_threads=1)
    pr["reg"] = lgb.train(dict(objective="l2", **kw), lgb.Dataset(X, y), 250).predict(Z); rel = np.clip(np.round(3 - y), 0, 7).astype(int)
    pr["rank"] = -lgb.train(dict(objective="lambdarank", lambdarank_truncation_level=8, **kw), lgb.Dataset(X, rel, group=g), 250).predict(Z); s = 0
    for (p, L, c, f), n in zip(b, h):
        i0 = c.argmin()
        for m in ("reg", "rank"): q = pr[m][s:s + n]; res[m].append(L[q.argmin()] - L[i0])
        q = pr["reg"][s:s + n]; j = q.argmin(); res["reg-margin"].append((L[j] - L[i0]) if q[i0] - q[j] > 0.2 else 0.0); s += n
for m, v in res.items(): v = np.array(v); print(f"{m:10s} {len(v)} states, change per decision {v.mean():+.3f} +- {v.std()/len(v)**.5:.3f}, changed {np.mean(v != 0):.0%}")
