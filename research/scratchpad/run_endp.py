import sys, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from dataclasses import replace
from santa.io import load_puzzles
from santa import bisect_order as B
P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[0::4]
for R in (48, 128):
    agg = dict(n=0, lo_in=0, hi_in=0, lo_leaf=0, hi_leaf=0)
    for p in P:
        st = {}
        B.solve(replace(p, registers=R), variant="pure", stats=st)
        for e in st["per_target"]:
            if e["kind"] != "mid":
                continue
            agg["n"] += 1
            for k in ("lo_in", "hi_in", "lo_leaf", "hi_leaf"):
                agg[k] += bool(e[k])
    print(R, {k: (round(v / agg["n"], 3) if k != "n" else v) for k, v in agg.items()})
