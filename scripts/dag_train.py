"""Fit the learned term of the C++ builder's final choice. dag_train.py OUT_WEIGHTS BASE_WEIGHTS LOSS(cost|clip|pair|best) LAMBDA TAU LABELS...
Score of candidate k = search cost + w.phi, lowest wins. cost: expected cost under softmax(-score/tau), linear in the noisy cost. clip: the same with costs capped at +-3 around the median.
pair: logistic on all pairs, weighted by the cost gap. best: cross-entropy to the best candidates (ties share). Prints held-out results by puzzle split."""
import sys, zlib
import numpy as np
from scipy.optimize import minimize
NF = 26; MASK = np.ones(NF); FAMS = 12

def load(files):
    G = {}
    for fi, f in enumerate(files):
        for l in open(f):
            w = l.split()
            if len(w) == 7 + NF: G.setdefault((fi, w[0], w[1]), []).append([float(x) for x in w[4:]])
    out = []
    for (fi, p, d), r in G.items():
        r = np.array(r)
        if len(r) > 1: out.append((p, r[:, 1], r[:, 2], r[:, 3:]))
    return out

def pack(D):
    K = max(len(d[1]) for d in D); n = len(D); L = np.zeros((n, K)); C = np.full((n, K), 1e3); F = np.zeros((n, K, NF)); M = np.zeros((n, K), bool)
    for i, (_, l, c, f) in enumerate(D): k = len(l); L[i, :k] = l - l.mean(); C[i, :k] = c; F[i, :k] = f; M[i, :k] = True
    return L, C, F, M

def loss(w, D, kind, lam, tau, sd):
    L, C, F, M = D; n = len(L)
    if kind == "clip": L = np.where(M, np.clip(L - np.nanmedian(np.where(M, L, np.nan), axis=1, keepdims=True), -3, 3), 0)
    z = -(C + F @ (w / sd)) / tau; z = np.where(M, z, -1e9)
    if kind == "pair":
        d = z[:, :, None] - z[:, None, :]; g = L[:, None, :] - L[:, :, None]; W = np.where((g > 0) & M[:, :, None] & M[:, None, :], np.minimum(g, 6), 0) / M.sum(1)[:, None, None]
        s = 1 / (1 + np.exp(np.clip(d, -50, 50))); f = (W * np.logaddexp(0, -d)).sum() / n; A = W * s; dz = -(A.sum(2) - A.sum(1)) / n
    else:
        q = np.exp(z - z.max(1, keepdims=True)); q /= q.sum(1, keepdims=True)
        if kind in ("cost", "clip"): e = (q * L).sum(1, keepdims=True); f = e.mean(); dz = q * (L - e) / n
        else: b = np.where(M, L, 1e9); t = (b <= b.min(1, keepdims=True) + 1e-6).astype(float); t /= t.sum(1, keepdims=True); f = -(t * np.log(q + 1e-12)).sum(1).mean(); dz = (q - t) / n
    return f + lam * (w @ w), np.einsum("nk,nkf->f", dz, F) * (-1 / tau) / sd + 2 * lam * w

def evalp(w, D):
    L, C, F, M = D; b = np.where(M, C, 1e9).argmin(1); q = np.where(M, C + F @ w, 1e9).argmin(1); i = np.arange(len(L)); d = L[i, q] - L[i, b]
    return d.mean(), d.std() / np.sqrt(len(d)), (q != b).mean()

def fit(D, kind, lam, tau):
    sd = D[2][D[3]].std(0) + 1e-6; r = minimize(loss, np.zeros(NF), args=(D, kind, lam, tau, sd), jac=True, method="L-BFGS-B", options=dict(maxiter=400)); return r.x / sd

if __name__ == "__main__":
    out, base, kind, lam, tau = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]); D = load(sys.argv[6:])
    fold = lambda p: zlib.crc32(p.encode()) % 5; res = []
    for k in range(5):
        a, b = [d for d in D if fold(d[0]) != k], [d for d in D if fold(d[0]) == k]
        if b: res.append((*evalp(fit(pack(a), kind, lam, tau), pack(b)), len(b)))
    n = sum(r[3] for r in res); m = sum(r[0] * r[3] for r in res) / n; se = np.sqrt(sum((r[1] * r[3]) ** 2 for r in res)) / n
    A = pack(D); w = fit(A, kind, lam, tau)
    print(f"{kind} lam {lam} tau {tau}: {n} states, label sd {A[0][A[3]].std():.2f}, held-out change per decision {m:+.3f} +- {se:.3f}, changed {sum(r[2]*r[3] for r in res)/n:.0%}, oracle {np.where(A[3], A[0], 1e9).min(1).mean() - A[0][np.arange(n), np.where(A[3], A[1], 1e9).argmin(1)].mean():+.2f}")
    if out != "-": keep = [l for l in open(base).read().split("\n") if l and not l.startswith("w ")] if base != "-" else []; open(out, "w").write("\n".join(keep + ["w " + " ".join(f"{x:.6f}" for x in w)]) + "\n")
