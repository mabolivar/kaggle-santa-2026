import sys
sys.path.insert(0, "src")
import numpy as np
import santa.p4_hub_share as P
from santa.solver import Planner
from santa.io import load_puzzles
p = [q for q in load_puzzles("data/practice_puzzles.csv") if q.id == "practice_0081"][0]
S = set(p.starting_values); limit = p.value_limit; rem = sorted(set(p.targets) - S)
pl = Planner(S, limit, budget=300)
price = {t: P.tree_cost(pl.plan(t)) for t in rem}
S_arr = np.array(sorted(S)); P_arr = np.array(sorted(pl.P))
c = P._screen(rem, price, S_arr, P_arr, limit, S, pl.P)
print(S, c[:5])
u = c[0][0]
q = P._planner_plus(pl, u, limit)
for t in rem:
    if t in q.P or q.two_step(t): print("hit", t)
print([t for t in rem if any((t-a)==u or t//a==u or t+a==u for a in S)][:5])
