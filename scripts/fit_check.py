"""Replay fit48 output with the official checker, keep the best per puzzle. fit_check.py FITOUT BASE.csv OUT.csv"""
import sys
sys.path[:0] = ["src"]
from santa.io import load_puzzles, load_submission, write_submission
from santa.verify import check_program
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}; B = load_submission(sys.argv[2]); O = {}
for l in open(sys.argv[1]):
    w = l.split(); q = [(w[k], int(w[k + 1]), int(w[k + 2]), int(w[k + 3])) for k in range(4, len(w), 4)]; i = w[0]; n = check_program(P[i], q); assert n == int(w[2])
    if i not in O or n < O[i][0]: O[i] = (n, int(w[1]), q)
g = 0
for i, (n, s, q) in sorted(O.items(), key=lambda t: len(B[t[0]])): d = len(B[i]) - n; g += max(0, d); print(i, "best so far", len(B[i]), "set", s, "fitted", n, "SAVES %d" % d if d > 0 else "")
print("saves", g); write_submission(sys.argv[3], {i: v[2] for i, v in O.items()})
