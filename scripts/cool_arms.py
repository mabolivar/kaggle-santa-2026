"""Paired comparison of separate dag_eval pickles (one arm each, equal CPU per puzzle). cool_arms.py BASE.csv A.pkl B.pkl ...   First arm is the reference."""
import pickle, sys
import numpy as np
sys.path[:0] = ["src"]
from santa.io import load_submission
S = load_submission(sys.argv[1]); D = [pickle.load(open(f, "rb")) for f in sys.argv[2:]]; n = [d["arms"][0][0] for d in D]; ids = [i for i in D[0]["ids"] if all((a, i) in d["res"] for a, d in zip(n, D))]
R = np.array([[d["res"][a, i] for a, d in zip(n, D)] for i in ids], float); best = np.array([len(S[i]) for i in ids]); print(len(ids), "puzzles, our best", best.sum())
for k, (a, d) in enumerate(zip(n, D)):
    x = R[:, k, 1] - R[:, 0, 1]; f = np.array([d["fit"].get((a, i), 999) for i in ids]); print(f"{a}: start {R[:, k, 0].sum():.0f}, cooled {R[:, k, 1].sum():.0f}, against {n[0]} {x.mean():+.2f} +- {x.std(ddof=1) / len(x) ** .5:.2f} per puzzle, better {(x < 0).sum()} worse {(x > 0).sum()} | fits {(f < 999).sum()}, saves on our best {np.maximum(best - f, 0).sum()}")
