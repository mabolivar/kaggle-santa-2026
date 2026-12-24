"""Can value survival be predicted on unseen puzzles? Five folds by puzzle. cool_net.py DATA.pkl [EPOCHS=60] [HIDDEN=32]
Compares single numbers, logistic regression, boosted trees and a graph network (3 rounds of messages along operand and user edges). Score: AUC within each run, non-target values only."""
import os, pickle, sys, zlib
os.environ.setdefault("XLA_FLAGS", "--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1")
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); R, NM = D["runs"], D["names"]; EP = int(sys.argv[2]) if len(sys.argv) > 2 else 60; H = int(sys.argv[3]) if len(sys.argv) > 3 else 32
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

import jax, jax.numpy as jnp
N = max(len(z) for z in Z); M = max(len(r["E"]) for r in R); F = len(NM)   # pad to one shape; E: operand -> result
pad = lambda k: (np.pad(Z[k], ((0, N - len(Z[k])), (0, 0))), np.pad(R[k]["E"], ((0, M - len(R[k]["E"])), (0, 0)), constant_values=N), np.pad(R[k]["y"].astype(float), (0, N - len(Z[k]))), np.pad((~R[k]["target"]).astype(float), (0, N - len(Z[k]))))
B = [np.stack(x) for x in zip(*[pad(k) for k in range(len(R))])]
def init(key, L=3):
    ks = iter(jax.random.split(key, 40)); d = lambda i, o, s=1.0: (jax.random.normal(next(ks), (i, o)) * s / i ** .5, jnp.zeros(o))
    return dict(inp=d(F, H), lay=[(d(3 * H, H), d(H, H)) for _ in range(L)], out=(d(H, H), d(H, 1, .01)))
lin = lambda p, x: x @ p[0] + p[1]
def net(p, x, e, key=None):
    h = jax.nn.relu(lin(p["inp"], x)); dg = lambda i: jnp.maximum(jnp.zeros(N + 1).at[i].add(1.0), 1)[:N, None]
    for a, b in p["lay"]:
        q = jnp.concatenate([h, jnp.zeros((1, H))]); up = jnp.zeros((N + 1, H)).at[e[:, 1]].add(q[e[:, 0]])[:N] / dg(e[:, 1]); dn = jnp.zeros((N + 1, H)).at[e[:, 0]].add(q[e[:, 1]])[:N] / dg(e[:, 0])
        u = lin(b, jax.nn.relu(lin(a, jnp.concatenate([h, up, dn], 1))))
        if key is not None: key, k2 = jax.random.split(key); u = u * jax.random.bernoulli(k2, .8, u.shape) / .8
        h = h + u
    return lin(p["out"][1], jax.nn.relu(lin(p["out"][0], h)))[:, 0]
def loss(p, b, key): z = jax.vmap(net, (None, 0, 0, 0))(p, b[0], b[1], jax.random.split(key, len(b[0]))); return ((jnp.logaddexp(0, z) - b[2] * z) * b[3]).sum() / b[3].sum()
@jax.jit
def step(p, m, v, t, b, key):
    g = jax.grad(loss)(p, b, key); tm = jax.tree_util.tree_map; m = tm(lambda a, c: .9 * a + .1 * c, m, g); v = tm(lambda a, c: .999 * a + .001 * c * c, v, g)
    return tm(lambda w, a, c: w * (1 - 1e-5) - 2e-3 * (a / (1 - .9 ** t)) / (jnp.sqrt(c / (1 - .999 ** t)) + 1e-8), p, m, v), m, v
pred = jax.jit(jax.vmap(net, (None, 0, 0))); gn = [np.zeros(len(z)) for z in Z]
for f in range(5):
    a, b = np.where(fold != f)[0], np.where(fold == f)[0]; rng = np.random.default_rng(f)
    for s in range(2):   # two nets averaged; fixed length of training, no peeking at the held-out fold
        p = init(jax.random.PRNGKey(10 * f + s)); m = v = jax.tree_util.tree_map(jnp.zeros_like, p); t = 0
        for ep in range(EP):
            o = rng.permutation(a)
            for i in range(0, len(o) - 7, 8): t += 1; p, m, v = step(p, m, v, t, [x[o[i:i + 8]] for x in B], jax.random.PRNGKey(1000 * f + t))
        q = np.asarray(pred(p, B[0][b], B[1][b]))
        for j, k in enumerate(b): gn[k] += q[j, :len(Z[k])]
g = score(gn); show("graph network", g, T); mix = [np.argsort(np.argsort(x)) + np.argsort(np.argsort(y)) for x, y in zip(gn, tr)]; show("network + trees", score(mix), T)
