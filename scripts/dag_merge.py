"""Turn dag_eval pickles into submission files (all replayed) and merge per puzzle with the current best. dag_merge.py BASE.csv OUT.csv FILE(.pkl|.csv)..."""
import pickle, sys
sys.path[:0] = ["src"]
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}; B = dict(load_submission(sys.argv[1])); L = {i: check_program(P[i], B[i]) for i in P}; t0 = sum(L.values())
for f in sys.argv[3:]:
    src = load_submission(f).items() if f.endswith(".csv") else [(i, [tuple(s) for s in q]) for (n, i), q in pickle.load(open(f, "rb"))["prog"].items()]; g = c = 0
    for i, q in src:
        try: n = check_program(P[i], q)
        except Exception: continue
        if n < L[i]: g += L[i] - n; c += 1; L[i] = n; B[i] = q
    print(f"{f}: saves {g} on {c} improvements")
write_submission(sys.argv[2], B); R = load_submission(sys.argv[2]); assert sum(check_program(P[i], R[i]) for i in P) == sum(L.values()) and len(R) == 1000; print(t0, "->", sum(L.values()))
