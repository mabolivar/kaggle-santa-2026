import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.p6_pulse_target import solve
from santa.verify import check_program
tl, nb, cmp_, tag, W = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "1", sys.argv[4], int(sys.argv[6])
lim = int(sys.argv[5]) or None
ps = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][:lim]
base = json.load(open("/tmp/claude-0/s/919499637705/scratchpad/p6/base.json"))
out = {}
for p in ps:
    st = {}
    t = time.time()
    prog = solve(p, time_limit=tl, node_budget=nb, width=W, max_c0=int(sys.argv[7]) if len(sys.argv) > 7 else 8, compare_v2=cmp_, stats=st)
    dt = time.time() - t
    try:
        check_program(p, prog); ok = True
    except Exception as e:
        ok = False; print("INVALID", p.id, e)
    out[p.id] = dict(family=p.family, p6=len(prog), t=dt, ok=ok, **st)
    print(p.id, p.family, "v2", base[p.id]["v2"], "p6", len(prog), f"{dt:.2f}s", st, flush=True)
json.dump(out, open(f"/tmp/claude-0/s/919499637705/scratchpad/p6/{tag}.json", "w"))
