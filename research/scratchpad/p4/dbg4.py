import sys, json
sys.path.insert(0, "src")
import santa.p4_hub_share as P
from santa.io import load_puzzles
orig_screen = P._screen
def scr(rem, price, S_arr, P_arr, limit, Sset, Pd, **kw):
    c = orig_screen(rem, price, S_arr, P_arr, limit, Sset, Pd, **kw)
    have = {u for u, _ in c}
    return c + [(int(u), 0.0) for u in P_arr.tolist() if u not in have]
P._screen = scr
orig = P._hub_search
def hs(*a, **kw):
    r = orig(*a, **kw)
    if r: print("HUB", r[1], "gain", r[0], "gross", r[4], "c", r[5], "deps", [(t, a[1][t]) for t in r[3]], "nS", len(a[2]))
    return r
P._hub_search = hs
kw = json.loads(sys.argv[1])
ps = load_puzzles("data/practice_puzzles.csv")
for pid in sys.argv[2:]:
    p = [q for q in ps if q.id == pid][0]
    st = {}; prog = P.solve(p, stats=st, **kw); print(pid, len(prog), st)
