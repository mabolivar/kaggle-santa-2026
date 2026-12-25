"""DAgger loop for the C++ builder: roll in with the current policy, label, aggregate, refit, select on validation length.
dag_loop.py DIR FIRST_POLICY BASE ROUNDS THREADS STATES HORIZON LABELFILES...   Resumable: finished rounds are skipped."""
import os, subprocess, sys
D = "/home/user/wt3/dag/"; out, pol, base, R, thr, per, H = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6], sys.argv[7]; L = sys.argv[8:]
here = os.path.dirname(os.path.abspath(__file__)); os.makedirs(D + out, exist_ok=True); env = dict(os.environ, OMP_NUM_THREADS=thr)
def val(w, f):
    subprocess.run([D + "dagb", "build", D + "val.txt", w, thr], stdout=open(f, "w"), check=True); r = [l.split() for l in open(f)]
    return sum(600 if x[2] == "FAIL" else int(x[2]) for x in r)
def scaled(src, dst, a): open(dst, "w").write("\n".join("w " + " ".join(f"{float(v) * a:.6f}" for v in l.split()[1:]) if l.startswith("w ") else l for l in open(src).read().strip().split("\n")) + "\n")
best = (val(pol, f"{D}{out}/val_start.txt"), pol); print("start", best, flush=True)
for r in range(1, R + 1):
    lab = f"{D}{out}/lab{r}.txt"
    if not os.path.exists(lab + ".ok"):
        subprocess.run([D + "dagb", "collect", D + "trs.txt", pol, thr, "0", str(100 + r), per, "8", H], stdout=open(lab, "w"), check=True); open(lab + ".ok", "w")
    L.append(lab); res = []
    for k, lam in (("pair", "0.0003"), ("best", "0.0003"), ("clip", "0.001")):
        w = f"{D}{out}/w{r}_{k}"; print("  ", subprocess.run([sys.executable, here + "/dag_train.py", w, base, k, lam, "1", *L], capture_output=True, text=True, env=env).stdout.strip(), flush=True)
        for a in (0.7, 1.0, 1.5): wa = f"{w}_{a}"; scaled(w, wa, a); res.append((val(wa, f"{D}{out}/val{r}_{k}_{a}.txt"), wa))
    res.sort(); print(f"round {r}:", " ".join(f"{os.path.basename(w)}={v}" for v, w in res), flush=True)
    pol = res[0][1]; best = min(best, res[0]); print("best so far", best, flush=True); open(f"{D}{out}/best", "w").write(best[1])
