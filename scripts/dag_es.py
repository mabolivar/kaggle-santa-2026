"""Direct search on the builder's weights: the control for DAgger. dag_es.py BASE OUT THREADS SECONDS [sigma=0.15] [puzzles=96] [ks=raw]
CMA-ES (diagonal) on the same learned weights plus the 7 cost-model weights, minimising mean build length relative to the base on a
fresh random batch of training puzzles per generation. Selection between generations uses the validation file, written after each check."""
import os, random, subprocess, sys, time
import numpy as np
D = "/home/user/wt3/dag/"; base, out, thr, T = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]); sig = float(sys.argv[5]) if len(sys.argv) > 5 else 0.15; NP = int(sys.argv[6]) if len(sys.argv) > 6 else 96
NF, H0 = 26, [3.1766856742724006, 2.680483390522748, -0.08334879410289421, 1.7246724972754144, -1.5202436452353532, -0.7259701629945955, 2.819972291233329]
keep, w0, h0 = [], np.zeros(NF), np.array(H0)
for l in open(base):
    k = l.split()
    if k and k[0] == "w": w0 = np.array(k[1:], float)
    elif k and k[0] == "h": h0 = np.array(k[1:], float)
    elif k: keep.append(l.strip())
train = open(D + "train.txt").read().strip().split("\n"); tag = os.path.basename(out)
def write(x, f): open(f, "w").write("\n".join(keep + ["w " + " ".join(f"{v:.6f}" for v in x[:NF]), "h " + " ".join(f"{v:.6f}" for v in x[NF:])]) + "\n")
def build(x, puz):
    write(x, f"{D}{tag}.tmp"); r = subprocess.run([D + "dagb", "build", puz, f"{D}{tag}.tmp", thr], capture_output=True, text=True, timeout=900).stdout
    return {l.split()[0]: (400 if l.split()[2] == "FAIL" else int(l.split()[2])) for l in r.strip().split("\n")}
x0 = np.concatenate([w0, h0]); n = len(x0); lam = 12; mu = 6; W = np.log(mu + .5) - np.log(np.arange(1, mu + 1)); W /= W.sum(); me = 1 / (W @ W)
cs = (me + 2) / (n + me + 5); ds = 1 + cs; cc = 4 / (n + 4); c1 = 2 / ((n + 1.3) ** 2 + me) * (n + 2) / 3; cm = min(1 - c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me) * (n + 2) / 3); chi = n ** .5 * (1 - 1 / (4 * n))
C = np.ones(n); ps = np.zeros(n); pc = np.zeros(n); x = x0.copy(); t0 = time.time(); best = sum(build(x, D + "val.txt").values()); print("val start", best, flush=True); g = 0; rng = np.random.default_rng(5); write(x, out)
while time.time() - t0 < T:
    g += 1; batch = f"{D}{tag}.batch"; open(batch, "w").write("\n".join(random.sample(train, NP)) + "\n"); Z = rng.normal(size=(lam, n)); X = x + sig * np.sqrt(C) * Z; f = []
    R = [build(q, batch) for q in X]; m = {i: np.mean([r[i] for r in R]) for i in R[0]}; f = np.array([np.mean([r[i] / m[i] for i in m]) for r in R])
    o = np.argsort(f)[:mu]; zw = W @ Z[o]; x = x + sig * np.sqrt(C) * zw; ps = (1 - cs) * ps + (cs * (2 - cs) * me) ** .5 * zw; pc = (1 - cc) * pc + (cc * (2 - cc) * me) ** .5 * np.sqrt(C) * zw
    C = (1 - c1 - cm) * C + c1 * pc ** 2 + cm * (W @ (C * Z[o] ** 2)); sig *= np.exp(cs / ds * (np.linalg.norm(ps) / chi - 1))
    if g % 5 == 0:
        v = sum(build(x, D + "val.txt").values()); print(f"gen {g} t {time.time()-t0:.0f} sigma {sig:.3f} spread {f.std()*100:.2f}% val {v}", flush=True)
        if v < best: best = v; write(x, out)
