import sys
sys.path.insert(0, "/tmp/claude-0/s/919499637705/scratchpad")
from harness import run, load_puzzles  # noqa
from santa.value_lns import warmup, improve  # noqa
from santa.io import load_submission  # noqa
P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")[::33][:30]
sub = load_submission("/home/user/kaggle-santa-2026/submissions/v12.csv")
warmup(P[0], sub[P[0].id])
run(P, [("v12_lns30", lambda p, st: improve(p, [sub[p.id]], time_limit=30.0))], sys.argv[1])
