"""How much of the cooled length belongs to the start? cool_ceiling.py PRE1.pkl PRE2.pkl ...  (dag_eval pickles: same starts, different cooling seeds)
Start effect = covariance between cooling seeds of the same start, within a puzzle; the rest is cooling luck."""
import pickle, sys
import numpy as np
D = [pickle.load(open(f, "rb")) for f in sys.argv[1:]]; arms = [n for n, _ in D[0]["arms"]]; ids = [i for i in D[0]["ids"] if all((a, i) in d["res"] for d in D for a in arms)]
C = np.array([[[d["res"][a, i][1] for d in D] for a in arms] for i in ids], float); S = np.array([[D[0]["res"][a, i][0] for a in arms] for i in ids], float); K = len(arms)
def est(k):
    c, s = C[k] - C[k].mean(1, keepdims=True), S[k] - S[k].mean(1, keepdims=True); d = len(k) * (K - 1); tot = (c ** 2).sum() / d / C.shape[2]
    cov = np.mean([(c[:, :, a] * c[:, :, b]).sum() / d for a in range(C.shape[2]) for b in range(a)]); m = c.mean(2); return cov, tot, (s * m).sum() / (s * s).sum(), np.corrcoef(s.ravel(), m.ravel())[0, 1]
r = np.random.default_rng(0); L = C.mean((1, 2)); ez = {5: 1.163, 8: 1.424}
for nm, k in (("all", np.arange(len(ids))), ("shorter half", np.argsort(L)[:len(L) // 2]), ("longer half", np.argsort(L)[len(L) // 2:])):
    cov, tot, sl, co = est(k); bs = np.array([est(r.choice(k, len(k)))[0] for _ in range(2000)]); lo, hi = np.percentile(bs, [5, 95]); sd = lambda v: max(v, 0) ** .5
    c = C[k]; pick = np.mean([c[np.arange(len(k)), c[:, :, a].argmin(1), b].mean() - c[:, :, b].mean() for a in range(2) for b in range(2) if a != b])
    print(f"{nm:13s} {len(k)} puzzles x {K} starts x {C.shape[2]} seeds: cooled sd {tot ** .5:.2f}, start effect sd {sd(cov):.2f} (90% {sd(lo):.2f}-{sd(hi):.2f}), share {cov / tot:.0%} | perfect choice of 5 saves {1.163 * sd(cov):.2f}, of 8 {1.424 * sd(cov):.2f} | "
          f"choose by one cooling, score on the other: {pick:+.2f} | start length: corr {co:+.2f}, slope {sl:+.2f}")
