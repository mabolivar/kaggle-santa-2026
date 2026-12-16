import sys, json, time
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.p5_pulse_order import solve
from santa.verify import check_program
TL = float(sys.argv[1]); step = int(sys.argv[2]); n = int(sys.argv[3])
cfgs = {"old": dict(dominance="remaining", lb_extra=False),
        "sound": dict(),
        "values": dict(dominance="values")}
if len(sys.argv) > 4:
    cfgs = {k: cfgs[k] for k in sys.argv[4].split(",")}
ps = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::step][:n]
out = open(f"/tmp/claude-0/s/919499637705/scratchpad/p5dom/res_{TL}_{n}.jsonl", "a")
for p in ps:
    for name, kw in cfgs.items():
        st = {}
        prog = solve(p, time_limit=TL, table_K=3, stats=st, **kw)
        try:
            check_program(p, prog); inv = 0
        except Exception:
            inv = 1
        st.pop("trace", None)
        rec = dict(id=p.id, fam=p.family, cfg=name, L=len(prog), inv=inv, **st)
        out.write(json.dumps(rec) + "\n"); out.flush()
        print(p.id, p.family, name, len(prog), st.get("v2"), {k: st[k] for k in ("pops","children","completions","prune_bound","prune_bound_extra","prune_dom","prune_dom_pop","prune_rollback","shadow_rollback","extra1","extra2","extra3")}, st.get("error"), flush=True)
