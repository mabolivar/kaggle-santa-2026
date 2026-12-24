"""Learn from the cooled-program teacher and test the transfer to long puzzles. exp_fit.py WEIGHTS OUT.weights
Labels (dagb expert): wasted values per option. Reference = today's score. All models learn a correction to that score that starts at zero."""
import sys
import numpy as np
import lightgbm as lgb
from scipy.optimize import minimize
D = "/home/user/wt3/dag/st/"; NF, NX = 26, 14; w0 = np.array([float(x) for l in open(sys.argv[1]) if l.startswith("w ") for x in l.split()[1:]])
def load(*fs):
    G = {}
    for fi, f in enumerate(fs):
        for l in open(D + f):
            w = l.split()
            if len(w) == 7 + NF + NX: G.setdefault((fi, w[0], w[1], w[2]), []).append([float(x) for x in w[5:]])
    o = []; seen = {}
    for k, r in G.items():
        r = np.array(r); key = (k[1], k[2], len(r), r[0, 1])
        if len(r) > 1: o.append((k[1], np.minimum(r[:, 0] - r[:, 0].min(), 6), r[:, 1] + r[:, 2:2 + NF] @ w0, r[:, 2:]))
    return o
def pack(S):
    K = max(len(s[1]) for s in S); n = len(S); L = np.zeros((n, K)); C = np.full((n, K), 1e3); F = np.zeros((n, K, NF + NX)); M = np.zeros((n, K), bool)
    for i, (_, l, c, f) in enumerate(S): k = len(l); L[i, :k], C[i, :k], F[i, :k], M[i, :k] = l, c - c.min(), f, True
    return L, C, F, M
def ev(S, z):   # change in wasted values per decision against today's choice, clustered by puzzle
    d = {}
    for (p, l, c, _), q in zip(S, z): d.setdefault(p, []).append(l[(c + q).argmin()] - l[c.argmin()])
    a = np.array([np.mean(v) for v in d.values()]); return f"{a.mean():+.3f} +- {a.std() / len(a) ** .5:.3f}"
def linear(P, idx, lam=1e-3):
    L, C, F, M = P; F = F[:, :, idx]; sd = F[M].std(0) + 1e-6; F = F / sd; n = len(L); T = np.where(M, np.exp(-L / .3), 0); T /= T.sum(1, keepdims=True)
    def f(w):
        z = np.where(M, -(C + F @ w), -1e9); z -= z.max(1, keepdims=True); q = np.exp(z); s = q.sum(1, keepdims=True); q /= s
        return -(T * np.where(M, z - np.log(s), 0)).sum() / n + lam * w @ w, np.einsum("nk,nkf->f", T - q, F) / n + 2 * lam * w
    w = minimize(f, np.zeros(len(idx)), jac=True, method="L-BFGS-B", options=dict(maxiter=300)).x / sd; o = np.zeros(NF + NX); o[idx] = w; return o
def trees(S):   # list-wise ranking; today's score, relative to the best option, is an input, and breaks ties
    X = np.concatenate([np.c_[s[3], np.minimum(s[2] - s[2].min(), 8)] for s in S]); y = np.concatenate([np.round(6 - s[1]).astype(int) for s in S])
    m = lgb.train(dict(objective="lambdarank", lambdarank_truncation_level=8, label_gain=[0, 1, 2, 3, 4, 5, 6], learning_rate=.05, num_leaves=15, min_data_in_leaf=200, feature_fraction=.6, bagging_fraction=.7, bagging_freq=1, verbose=-1, num_threads=1, seed=1), lgb.Dataset(X, y, group=[len(s[1]) for s in S]), 200)
    return lambda s: -1e3 * m.predict(np.c_[s[3], np.minimum(s[2] - s[2].min(), 8)], num_threads=1)
A = dict(small_medium=load("e_sm.txt"), long=load("e_lt.txt")); A["all"] = A["small_medium"] + A["long"]; T = dict(val_small=load("e_val0.txt"), val_medium=load("e_val1.txt"), long_unseen=load("e_lh.txt", "e_val2.txt"))
for k, S in {**A, **T}.items(): print(f"{k}: {len(S)} decisions, {len({s[0] for s in S})} puzzles, today's choice wastes {np.mean([s[1][s[2].argmin()] for s in S]):.2f} more than the best option, random {np.mean([s[1].mean() for s in S]):.2f}")
old, full = np.arange(NF), np.arange(NF + NX)
for k, S in A.items():
    P = pack(S); mods = dict(linear_26=linear(P, old), linear_40=linear(P, full)); print("trained on", k)
    for n, w in mods.items(): print(f"   {n:10s}", " | ".join(f"{t} {ev(X, [s[3] @ w for s in X])}" for t, X in T.items()), flush=True)
    g = trees(S); print(f"   {'trees_40':10s}", " | ".join(f"{t} {ev(X, [g(s) for s in X])}" for t, X in T.items()), flush=True)
    w = mods["linear_40"]; keep = [l for l in open(sys.argv[1]).read().split("\n") if l and not l.startswith(("w ", "x "))]
    open(f"{sys.argv[2]}_{k}", "w").write("\n".join(keep + ["w " + " ".join(f"{x:.6f}" for x in w0 + w[:NF]), "x " + " ".join(f"{x:.6f}" for x in w[NF:])]) + "\n")
