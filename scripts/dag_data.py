"""Puzzle files for the C++ builder, with fixed splits. Sealed ids and the frontier holdout never appear. dag_data.py OUTDIR"""
import json, random, sys
sys.path[:0] = ["src", "scripts"]
from santa.io import load_puzzles, load_submission
import fwd_pulse_gate as g
out = sys.argv[1]; P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv"); Q = load_puzzles("data/practice_puzzles.csv")
bad = set(g.sealed_ids()) | set(json.load(open("subsets/frontier.json"))["holdout"]) | {"practice_0023"}; own = load_submission("/home/user/wt3/own/own_v26.csv")
r = random.Random(77); A = sorted((p for p in P if p.id not in bad and len(own[p.id]) >= 60), key=lambda p: p.id); r.shuffle(A)
band = lambda p: 0 if len(own[p.id]) < 130 else 1 if len(own[p.id]) < 190 else 2
S = {"val": [], "test": [], "train": []}
for b in range(3):
    X = [p for p in A if band(p) == b]; S["val"] += X[:16]; S["test"] += X[16:32]; S["train"] += X[32:]
for k, v in S.items():
    with open(f"{out}/{k}.txt", "w") as f:
        for p in v: f.write(" ".join(map(str, [p.id, p.value_limit, len(p.starting_values), *p.starting_values, len(p.targets), *p.targets])) + "\n")
    print(k, len(v), sum(len(own[p.id]) for p in v))
