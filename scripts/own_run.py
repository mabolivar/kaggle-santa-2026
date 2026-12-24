"""Resumable slow-cooling run over our own programs (own starts only; never pass a public file).
own_run.py BEST.csv DIR SECS SEED [BATCH=32] [MIN=60] [MAX]   Works in batches on 4 threads, order: 100-200 writes, then longer, then shorter.
After each batch it verifies, keeps improvements in DIR/best.csv and records the batch in DIR/done, so a restart continues."""
import os, subprocess, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program, score_submission
best, d, secs, seed = sys.argv[1:5]; n = int(sys.argv[5]) if len(sys.argv) > 5 else 32; mn = int(sys.argv[6]) if len(sys.argv) > 6 else 60; mx = int(sys.argv[7]) if len(sys.argv) > 7 else 999
os.makedirs(d, exist_ok=True); cur = f"{d}/best.csv"; done = f"{d}/done"
P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv"); byid = {p.id: p for p in P}
if not os.path.exists(cur): write_submission(cur, load_submission(best))
S0 = load_submission(best); fin = set(open(done).read().split()) if os.path.exists(done) else set()
key = lambda i: (0 if 100 <= len(S0[i]) <= 200 else 1 if len(S0[i]) > 200 else 2, len(S0[i]))
ids = [i for i in sorted(S0, key=key) if mn <= len(S0[i]) < mx and i not in fin]
env = dict(os.environ, FR_REF=cur, FR_EXTRA="--repair 20")
for k in range(0, len(ids), n):
    b = ids[k:k + n]
    subprocess.run([sys.executable, "scripts/fr_cool.py", cur, f"{d}/batch", secs, seed, "4", ",".join(b)], env=env, check=True, stdout=subprocess.DEVNULL)
    S, R = load_submission(cur), load_submission(f"{d}/batch.csv")
    for i in b:
        if i in R and check_program(byid[i], R[i]) < len(S[i]): S[i] = R[i]
    write_submission(cur + ".tmp", S); os.replace(cur + ".tmp", cur); open(done, "a").write("\n".join(b) + "\n")
    print(k + len(b), "of", len(ids), "total", score_submission(P, load_submission(cur)), flush=True)
