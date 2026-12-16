import sys
sys.path.insert(0, "/tmp/claude-0/s/919499637705/scratchpad")
from harness import run, load_puzzles  # noqa
from santa.cheapest_next import solve as v2  # noqa
from santa import bisect_order as B  # noqa

P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[0::4]
cfgs = [
    ("v2", lambda p, st: v2(p, budget=1000, score_budget=300, beam=3)),
    ("pure", lambda p, st: B.solve(p, variant="pure")),
    ("pure_nof1", lambda p, st: B.solve(p, variant="pure", force1=False)),
    ("pure_anch", lambda p, st: B.solve(p, variant="pure", anchors=True)),
    ("pure_dfs", lambda p, st: B.solve(p, variant="pure", dfs=True)),
    ("nbr1", lambda p, st: B.solve(p, variant="nbr", w=1)),
    ("nbr2", lambda p, st: B.solve(p, variant="nbr", w=2)),
    ("ends", lambda p, st: B.solve(p, variant="ends")),
    ("log", lambda p, st: B.solve(p, variant="log")),
]
run(P, cfgs, sys.argv[1])
