import sys
sys.path.insert(0, "/tmp/claude-0/s/919499637705/scratchpad")
from harness import run, load_puzzles  # noqa
from santa.cheapest_next import solve as v2  # noqa
from santa.pair_oracle import learned_v2  # noqa
from santa.virtual_registers import vr, STATS  # noqa
from santa import bisect_order as B  # noqa
from santa.io import load_submission  # noqa

P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")[::33][:30]
sub = load_submission("/home/user/kaggle-santa-2026/submissions/v12.csv")
V = lambda f: vr(f, (128, 96))  # noqa
f_v2 = lambda q: v2(q, budget=1000, score_budget=300, beam=3)  # noqa
f_ends = lambda q: B.solve(q, variant="ends")  # noqa
f_pd = lambda q: B.solve(q, variant="pure", dfs=True)  # noqa
f_pure = lambda q: B.solve(q, variant="pure")  # noqa
cfgs = [("v12", lambda p, st: sub[p.id])]
for name, f in (("v2", f_v2), ("learned_v2", learned_v2), ("ends", f_ends), ("pure_dfs", f_pd), ("pure", f_pure)):
    cfgs.append((name, lambda p, st, f=f: f(p)))
    g = V(f)
    cfgs.append((name + "_vr128", lambda p, st, g=g: g(p)))
cfgs.append(("bpulse_8s", lambda p, st: B.pulse(p, time_limit=8.0, variant="pure", stats=st)))
run(P, cfgs, sys.argv[1])
print(STATS)
