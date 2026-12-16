import sys
sys.path.insert(0, "/tmp/claude-0/s/919499637705/scratchpad")
from harness import run, load_puzzles  # noqa
from santa import grasp as G  # noqa
from santa.value_lns import warmup  # noqa
from santa.io import load_submission  # noqa

P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")[::33][:30]
sub = load_submission("/home/user/kaggle-santa-2026/submissions/v12.csv")
warmup(P[0], sub[P[0].id])
T = 30.0
which = sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 30
from santa.pair_oracle import learned_v2  # noqa
from santa.virtual_registers import vr  # noqa
from santa.value_lns import improve  # noqa
import time  # noqa
LV = vr(learned_v2, (128, 96))


def det_learned(p, st):
    t0 = time.time()
    prog = LV(p)
    st["starts"] = [len(prog)]
    return improve(p, [prog], time_limit=T - (time.time() - t0))


C = {
    "detL_vr": ("detlns_learned_vr128", det_learned),
    "grasp_vr": ("grasp_a0.2_vr128", lambda p, st: G.grasp(p, T, alpha=0.2, vr=128, stats=st)),
    "det_vr": ("detlns_vr128", lambda p, st: G.det_lns(p, T, vr=128)),
    "ms_vr": ("ms_nolns_a0.2_vr128", lambda p, st: G.grasp(p, T, alpha=0.2, vr=128, use_lns=False, relink=False, stats=st)),
    "grasp48": ("grasp_a0.2_48", lambda p, st: G.grasp(p, T, alpha=0.2, stats=st)),
    "det48": ("detlns_48", lambda p, st: G.det_lns(p, T)),
    "a0.1": ("grasp_a0.1_vr128", lambda p, st: G.grasp(p, T, alpha=0.1, vr=128, stats=st)),
    "a0.3": ("grasp_a0.3_vr128", lambda p, st: G.grasp(p, T, alpha=0.3, vr=128, stats=st)),
    "a0.5": ("grasp_a0.5_vr128", lambda p, st: G.grasp(p, T, alpha=0.5, vr=128, stats=st)),
    "graspL": ("grasp_learned_a0.2_vr128", lambda p, st: G.grasp(p, T, alpha=0.2, vr=128, learned=True, stats=st)),
    "msL": ("ms_nolns_learned_a0.2_vr128", lambda p, st: G.grasp(p, T, alpha=0.2, vr=128, learned=True, use_lns=False, relink=False, stats=st)),
    "L0.05": ("grasp_learned_a0.05_vr128", lambda p, st: G.grasp(p, T, alpha=0.05, vr=128, learned=True, stats=st)),
    "L0.1": ("grasp_learned_a0.1_vr128", lambda p, st: G.grasp(p, T, alpha=0.1, vr=128, learned=True, stats=st)),
    "L0.3": ("grasp_learned_a0.3_vr128", lambda p, st: G.grasp(p, T, alpha=0.3, vr=128, learned=True, stats=st)),
    "rank": ("grasp_a0.2_rank_vr128", lambda p, st: G.grasp(p, T, alpha=0.2, vr=128, rank_tb=True, stats=st)),
}
run(P[:n], [C[w] for w in which.split(",")], sys.argv[1])
