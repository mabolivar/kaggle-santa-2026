import sys, time, json, resource
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import bd_mitm
VARIANTS = {
 "base": dict(),
 "a_learned": dict(planner="learned"),
 "a_both": dict(both_planners=True),
 "b_mitm2": dict(mitm=2),
 "c13": dict(configs=bd_mitm.SEARCH_CONFIGS, time_limit=60.0),
 "b_base_mitm2": dict(mitm=2, time_limit=30.0),
 "c13_mitm2": dict(configs=bd_mitm.SEARCH_CONFIGS, mitm=2, time_limit=30.0),
}
which, var = sys.argv[1], sys.argv[2]
lo, hi = int(sys.argv[3]), int(sys.argv[4])
extra = json.loads(sys.argv[5]) if len(sys.argv) > 5 else {}
if which == "practice":
    P = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4]
else:
    P = load_puzzles("/home/user/kaggle-santa-2026/data/puzzles.csv")[:50]
    v8 = load_submission("/home/user/kaggle-santa-2026/submissions/v8.csv")
kw = dict(VARIANTS.get(var, {})); kw.update(extra)
out = open(f"res_{which}_{var}.jsonl", "a")
for p in P[lo:hi]:
    st = {}; t = time.perf_counter()
    prog = bd_mitm.solve(p, stats=st, **kw)
    n = check_program(p, prog); dt = time.perf_counter() - t
    rec = dict(id=p.id, fam=p.family, n=n, t=round(dt, 2), st={k: (round(v, 2) if isinstance(v, float) else v) for k, v in st.items()})
    if which == "scored": rec["v8"] = len(v8[p.id])
    out.write(json.dumps(rec) + "\n"); out.flush()
    print(rec, "rss", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, flush=True)
