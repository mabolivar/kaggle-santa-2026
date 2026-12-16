import sys, time, json
sys.path.insert(0, "src")
from collections import defaultdict
from santa.io import load_puzzles
from santa.p4_hub_share import solve
from santa.verify import check_program
kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
step = int(sys.argv[2]) if len(sys.argv) > 2 else 1
ps = load_puzzles("data/practice_puzzles.csv")[::4][::step]
fam = defaultdict(int); tot = 0; bad = 0; ts = []; hubs = users = 0; crash = 0
for p in ps:
    st = {}
    t = time.perf_counter(); prog = solve(p, stats=st, **kw); dt = time.perf_counter() - t
    try: check_program(p, prog)
    except Exception: bad += 1
    if "crash" in st: crash += 1; print("CRASH", p.id, st["crash"])
    ts.append(dt); fam[p.family] += len(prog); tot += len(prog)
    hubs += st.get("hubs", 0); users += st.get("hub_users", 0)
    print(p.id, p.family, len(prog), round(dt, 2), {k: st.get(k) for k in ("hubs","hub_users","hub_cands","rej_cost","rej_gross","rej_alt","t_hub","hub_pred_gain","hub_cost","finished_v2","finished_v1")}, flush=True)
print("KW", kw, "TOTAL", tot, dict(fam), "invalid", bad, "crash", crash, "s/puz", round(sum(ts)/len(ts),2), "max", round(max(ts),2), "hubs", hubs, "users", users)
