"""Frontier subset checker. fr_check.py CANDIDATE.csv [subset|holdout]: replays every program with
santa.verify.check_program and reports writes saved against the public start. Candidate may be partial."""
import json, sys
sys.path.insert(0, "src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
D = "/home/user/wt3/pub/"
S = json.load(open("subsets/frontier.json"))[sys.argv[2] if len(sys.argv) > 2 else "subset"]
P = {p.id: p for p in load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")}
pub, cand = load_submission(D + "public_124833.csv"), load_submission(sys.argv[1])
tot = 0
for i in S:
    a = check_program(P[i], pub[i]); b = check_program(P[i], cand[i]) if i in cand else None
    tot += max(0, a - b) if b is not None else 0
    print(i, "public", a, "candidate", b, "saved", None if b is None else a - b)
print("TOTAL saved (per-puzzle min with public):", tot)
