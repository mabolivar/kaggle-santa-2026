"""Small graph network over a program: one node per built value, messages along operand and user edges. Predicts whether each value survives cooling."""
import os
os.environ.setdefault("XLA_FLAGS", "--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1")
import jax, jax.numpy as jnp
import numpy as np
H = 32; tm = jax.tree_util.tree_map; lin = lambda p, x: x @ p[0] + p[1]

def init(key, F, L=3):
    ks = iter(jax.random.split(key, 40)); d = lambda i, o, s=1.0: (jax.random.normal(next(ks), (i, o)) * s / i ** .5, jnp.zeros(o))
    return dict(inp=d(F, H), lay=[(d(3 * H, H), d(H, H)) for _ in range(L)], out=(d(H, H), d(H, 1, .01)))

def net(p, x, e, key=None):
    N = x.shape[0]; h = jax.nn.relu(lin(p["inp"], x)); dg = lambda i: jnp.maximum(jnp.zeros(N + 1).at[i].add(1.0), 1)[:N, None]
    for a, b in p["lay"]:
        q = jnp.concatenate([h, jnp.zeros((1, H))]); up = jnp.zeros((N + 1, H)).at[e[:, 1]].add(q[e[:, 0]])[:N] / dg(e[:, 1]); dn = jnp.zeros((N + 1, H)).at[e[:, 0]].add(q[e[:, 1]])[:N] / dg(e[:, 0])
        u = lin(b, jax.nn.relu(lin(a, jnp.concatenate([h, up, dn], 1))))
        if key is not None: key, k2 = jax.random.split(key); u = u * jax.random.bernoulli(k2, .8, u.shape) / .8
        h = h + u
    return lin(p["out"][1], jax.nn.relu(lin(p["out"][0], h)))[:, 0]

def pad(runs, mu, sd):   # one shape for all; missing nodes and edges point to an empty slot
    N = max(len(r["X"]) for r in runs) + 31 & ~31; M = max(len(r["E"]) for r in runs) + 63 & ~63; g = lambda v, fill=0: np.pad(v, [(0, N - len(v))] + [(0, 0)] * (v.ndim - 1), constant_values=fill)
    return [np.stack(z).astype(t) for z, t in zip(zip(*[(g((r["X"] - mu) / sd), np.pad(r["E"], ((0, M - len(r["E"])), (0, 0)), constant_values=N), g(np.asarray(r.get("y", r["target"]), float)), g((~r["target"]).astype(float))) for r in runs]), (np.float32, np.int32, np.float32, np.float32))]

def loss(p, b, key):
    z = jax.vmap(net, (None, 0, 0, 0))(p, b[0], b[1], jax.random.split(key, len(b[0]))); return ((jnp.logaddexp(0, z) - b[2] * z) * b[3]).sum() / b[3].sum()

@jax.jit
def step(p, m, v, t, b, key):
    g = jax.grad(loss)(p, b, key); m = tm(lambda a, c: .9 * a + .1 * c, m, g); v = tm(lambda a, c: .999 * a + .001 * c * c, v, g)
    return tm(lambda w, a, c: w * (1 - 1e-5) - 2e-3 * (a / (1 - .9 ** t)) / (jnp.sqrt(c / (1 - .999 ** t)) + 1e-8), p, m, v), m, v

def train(runs, epochs=30, seeds=2, seed=0):
    """Fixed training length; no look at held-out data. Returns a model for predict()."""
    X = np.concatenate([r["X"] for r in runs]); mu, sd = X.mean(0), X.std(0) + 1e-6; B = pad(runs, mu, sd); P = []
    for s in range(seeds):
        rng = np.random.default_rng(100 * seed + s); p = init(jax.random.PRNGKey(100 * seed + s), X.shape[1]); m = v = tm(jnp.zeros_like, p); t = 0
        for _ in range(epochs):
            o = rng.permutation(len(runs))
            for i in range(0, len(o) - 7, 8): t += 1; p, m, v = step(p, m, v, t, [x[o[i:i + 8]] for x in B], jax.random.PRNGKey(1000 * seed + 77 * s + t))
        P.append(tm(np.asarray, p))
    return dict(mu=mu, sd=sd, nets=P)

_pred = jax.jit(jax.vmap(net, (None, 0, 0)))
def predict(model, runs):
    """Log-odds of survival, one array per run."""
    B = pad(runs, model["mu"], model["sd"]); z = sum(np.asarray(_pred(p, B[0], B[1])) for p in model["nets"]) / len(model["nets"]); return [z[k, :len(r["X"])] for k, r in enumerate(runs)]
