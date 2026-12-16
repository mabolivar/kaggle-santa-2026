import sys
sys.path.insert(0, "/tmp/claude-0/s/919499637705/scratchpad")
from harness import run, load_puzzles  # noqa
from santa.cheapest_next import solve as v2  # noqa
from santa.p5_pulse_order import solve as p5  # noqa
from santa.pair_oracle import learned_v2  # noqa
from santa.virtual_registers import vr, STATS  # noqa
from santa import bisect_order as B  # noqa

P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[0::4]
best = sys.argv[2]
kw = dict(ends=dict(variant="ends"), nbr2=dict(variant="nbr", w=2), pure=dict(variant="pure"),
          pure_dfs=dict(variant="pure", dfs=True))[best]
pv = vr(lambda q: B.solve(q, **kw), (128, 96))
pdv = vr(lambda q: B.solve(q, variant="pure", dfs=True), (128, 96))
v2v = vr(lambda q: v2(q, budget=1000, score_budget=300, beam=3), (128, 96))
lv = vr(learned_v2, (128, 96))
cfgs = [
    ("pure_anch", lambda p, st: B.solve(p, variant="pure", anchors=True)),
    ("p5_8s", lambda p, st: p5(p, time_limit=8.0, table_K=3)),
    ("bpulse_8s", lambda p, st: B.pulse(p, time_limit=8.0, variant="pure", stats=st)),
    ("bpulse_nbr_8s", lambda p, st: B.pulse(p, time_limit=8.0, variant="nbr", stats=st)),
    ("learned_v2", lambda p, st: learned_v2(p)),
    (best + "_vr128", lambda p, st: pv(p)),
    ("pure_dfs_vr128", lambda p, st: pdv(p)),
    ("v2_vr128", lambda p, st: v2v(p)),
    ("learned_v2_vr128", lambda p, st: lv(p)),
]
run(P, cfgs, sys.argv[1])
print(STATS)
