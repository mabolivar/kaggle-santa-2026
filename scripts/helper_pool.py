"""Can the useful new helpers be found among all possible ones? helper_pool.py JOBS OUT [JOBS OUT ...]   (engine jobs and output of dag_eval, own programs only)
Pool: every value that one step makes from the build. Useful: in the cooled program, not in the build. Reports coverage, pool size, and how a model ranks unseen puzzles' pools.
PRIOR=file: also fit an additive model (5 tables of 32 numbers, the form the engine reads) on puzzles not listed in SKIP, and write it."""
import os, sys
import numpy as np
import lightgbm as lgb
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
sys.path[:0] = ["src", "scripts"]
import cool_data as C
F = {"+": int.__add__, "-": int.__sub__, "*": int.__mul__, "/": int.__floordiv__}; rows = []; cov = []; bins = []
def builds(f):
    it = iter(open(f)); o = {}
    for l in it:
        w = l.split(); p = C.P[w[1]]; v = list(p.starting_values)
        for _ in range(int(w[4])): q, a, b, d = next(it).split(); v.append(F[q](v[int(a)], v[int(b)]))
        o[w[1]] = v
    return o
for jf, of in zip(sys.argv[1::2], sys.argv[2::2]):
    B = builds(jf)
    for i, new in C.read_cooled(of).items():
        if i in C.bad: continue
        p = C.P[i]; S = np.array(sorted(set(B[i])), dtype=np.int64)
        L = p.value_limit; st = set(S.tolist()); a, b = np.triu_indices(len(S)); x, y = S[b], S[a]          # x >= y
        fl = x.astype(float) * y; parts = [(x + y, 0), (x - y, 1), (np.where(fl <= min(L, 9e18), x * y, 0), 2), (np.where(x % y == 0, x // y, 0), 3)]
        v = np.concatenate([q for q, _ in parts]); k = np.concatenate([np.full(len(q), j) for q, j in parts]); ok = (v > 0) & (v <= L); v, k = v[ok], k[ok]
        u, inv = np.unique(v, return_inverse=True); cnt = np.stack([np.bincount(inv, k == j, len(u)) for j in range(4)], 1); keep = ~np.isin(u, S); u, cnt = u[keep], cnt[keep]
        good = np.array(sorted(set(new) - st), dtype=np.int64); c = cnt.sum(1); two = c >= 2
        cov.append((i, len(good), np.isin(good, u).sum(), np.isin(good, u[two]).sum(), len(u), two.sum()))
        u, cnt, c = u[two], cnt[two], c[two]; g = u[:, None]; tz = np.log2((u & -u).astype(float)); sm = sum((u % q == 0).astype(float) for q in (3, 5, 7, 9, 11, 13)); lu = np.log2(u.astype(float)); r = lambda z: z.argsort().argsort() / len(z)
        near = np.searchsorted(S, u); gap = np.minimum(np.abs(u - S[np.clip(near, 0, len(S) - 1)]), np.abs(u - S[np.clip(near - 1, 0, len(S) - 1)]))
        X = np.c_[lu, lu / np.log2(float(L)), np.log2(c), r(c), cnt, tz, sm, np.log2(gap + 1.0), np.full(len(u), len(S)), np.full(len(u), np.log2(len(u)))]; rows.append((i, X, np.isin(u, good)))
        T5 = np.c_[np.minimum(31, (24 * lu / np.log2(float(L))).astype(int)), np.minimum(31, (lu / 2).astype(int)), np.minimum(31, (3 * np.log2(c.astype(float))).astype(int)), np.minimum(31, tz.astype(int)), sm.astype(int)]; bins.append(T5)
c = np.array([r[1:] for r in cov], float).sum(0); n = len(cov); print(f"{n} runs, {len({r[0] for r in cov})} puzzles: new values in the cooled program {c[0] / n:.0f} per run; one step from the build {100 * c[1] / c[0]:.0f}%, reachable in two or more ways {100 * c[2] / c[0]:.0f}%; pool {c[3] / n:.0f}, two or more ways {c[4] / n:.0f}")
ids = sorted({r[0] for r in rows}); fold = {i: j % 4 for j, i in enumerate(np.random.default_rng(1).permutation(ids))}; R = []
for f in range(4):
    tr = [r for r in rows if fold[r[0]] != f]; X = np.concatenate([r[1] for r in tr]); y = np.concatenate([r[2] for r in tr])
    m = lgb.train(dict(objective="binary", learning_rate=.05, num_leaves=31, min_data_in_leaf=200, verbose=-1, num_threads=1, seed=1), lgb.Dataset(X, y), 150)
    for i, X, y in rows:
        if fold[i] != f or not y.any(): continue
        z = {"model": m.predict(X, num_threads=1), "number of ways": X[:, 2], "small first": -X[:, 0]}
        for k, s in z.items():
            o = np.argsort(-s, kind="stable"); n1 = y.sum(); auc = (np.argsort(np.argsort(s, kind="stable"))[y].sum() - n1 * (n1 - 1) / 2) / (n1 * (len(y) - n1)); R.append((k, i, auc, y[o[:100]].sum(), y[o[:1000]].sum(), n1, 1000 * n1 / len(y)))
for k in ("model", "number of ways", "small first"):
    q = np.array([r[2:] for r in R if r[0] == k], float); print(f"{k:15s} ranking quality (AUC) {q[:, 0].mean():.3f} | useful values in its top 100: {q[:, 1].mean():.1f}, top 1000: {q[:, 2].mean():.1f}, of {q[:, 3].mean():.1f}; random 1000 would hold {q[:, 4].mean():.1f}")
def additive(tr):   # logistic regression on the five tables, one free level per run
    Z = np.concatenate([bins[j] for j in tr]); y = np.concatenate([rows[j][2] for j in tr]).astype(float); g = np.concatenate([np.full(len(bins[j]), k) for k, j in enumerate(tr)]); n = len(y)
    col = np.c_[Z + 32 * np.arange(5), 160 + g]; A = csr_matrix((np.ones(col.size), col.ravel(), np.arange(0, col.size + 1, 6)), shape=(n, 160 + len(tr)))
    def f(w):
        z = A @ w; return (np.logaddexp(0, z) - y * z).sum() + (w[:160] ** 2).sum(), A.T @ (1 / (1 + np.exp(-z)) - y) + np.r_[2 * w[:160], np.zeros(len(tr))]
    return minimize(f, np.zeros(160 + len(tr)), jac=True, method="L-BFGS-B", options=dict(maxiter=500)).x[:160].reshape(5, 32)
q = []
for f in range(4):
    w = additive([j for j, r in enumerate(rows) if fold[r[0]] != f])
    for j, (i, X, y) in enumerate(rows):
        if fold[i] == f and y.any(): s = w[np.arange(5), bins[j]].sum(1); o = np.argsort(-s, kind="stable"); n1 = y.sum(); e = np.exp(s); q.append(((np.argsort(np.argsort(s, kind="stable"))[y].sum() - n1 * (n1 - 1) / 2) / (n1 * (len(y) - n1)), y[o[:100]].sum(), (e[y].sum() / e.sum()) / y.mean()))
q = np.array(q); print(f"additive tables ranking quality (AUC) {q[:, 0].mean():.3f} | top 100: {q[:, 1].mean():.1f} | drawing by exp(score) finds useful values {q[:, 2].mean():.2f} times as often as uniform drawing")
if "PRIOR" in os.environ: np.savetxt(os.environ["PRIOR"], additive(range(len(rows))), fmt="%.4f")
