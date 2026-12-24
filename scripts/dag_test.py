"""U5: score both arms from checked programs. dag_test.py CONT.pkl NEW.pkl FIT.csv BASE.csv"""
import pickle, sys
import numpy as np
sys.path[:0] = ["src"]
from santa.io import load_submission
c, n = (pickle.load(open(f, "rb")) for f in sys.argv[1:3]); F = load_submission(sys.argv[3]); B = load_submission(sys.argv[4]); I = c["ids"]
b = {i: len(B[i]) for i in I}; C = {i: min(b[i], c["fit"].get(("cont", i), 999)) for i in I}; N1 = {i: min(b[i], n["fit"].get(("n1", i), 999)) for i in I}; N2 = {i: min(N1[i], n["fit"].get(("n2", i), 999)) for i in I}; NF = {i: min(N2[i], len(F[i]) if i in F else 999) for i in I}
assert set(n["ids"]) == set(I)
for nm, f in (("<130", lambda v: v < 130), ("130-189", lambda v: 130 <= v < 190), ("190+", lambda v: v >= 190), ("all", lambda v: 1)):
    k = [i for i in I if f(b[i])]
    if not k: continue
    d = np.array([NF[i] - C[i] for i in k]); print(f"{nm:8s} {len(k)} puzzles, best before {sum(b[i] for i in k)} | continue {sum(C[i] for i in k)} | new builds: one {sum(N1[i] for i in k)}, two {sum(N2[i] for i in k)}, two + fitter {sum(NF[i] for i in k)} | new minus continue {d.mean():+.2f} +- {d.std(ddof=1)/len(d)**.5:.2f}, better {(d<0).sum()} worse {(d>0).sum()} | best of all {sum(min(C[i], NF[i]) for i in k)}")
