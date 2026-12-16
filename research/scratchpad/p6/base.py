import sys, time, json
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.solver import solve as v1
from santa.cheapest_next import solve as v2
from santa.verify import check_program
ps = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4]
out = {}
for p in ps:
    r = {"family": p.family}
    for name, f in (("v1", lambda p: v1(p, budget=1000, beam=3)), ("v2", lambda p: v2(p, budget=1000, score_budget=300, beam=3))):
        t = time.time()
        try:
            prog = f(p); check_program(p, prog); r[name] = len(prog)
        except Exception as e:
            r[name] = None; print("ERR", p.id, name, e)
        r[name + "_t"] = time.time() - t
    out[p.id] = r
    print(p.id, r, flush=True)
json.dump(out, open("/tmp/claude-0/s/919499637705/scratchpad/p6/base.json", "w"))
