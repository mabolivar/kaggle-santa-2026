import sys, time, math, random
sys.path.insert(0, "/home/user/kaggle-santa-2026/src")
from santa.io import load_puzzles
from santa.solver import Planner
p = load_puzzles("/home/user/kaggle-santa-2026/data/practice_puzzles.csv")[::4][0]
pl = Planner(set(p.starting_values) | set(p.targets[:40]), p.value_limit)
Sl = pl.Sl; P = pl.P; Pk = P.keys()
def two_exists(t):
    c2 = [t - c for c in Sl]
    c2 += [t + c for c in Sl]
    c2 += [c - t for c in Sl]
    c2 += [t // c for c in Sl if t % c == 0]
    c2 += [t * c for c in Sl]
    c2 += [c // t for c in Sl if c % t == 0]
    if t % 2 == 0: c2.append(t // 2)
    r = math.isqrt(t)
    if r * r == t: c2.append(r)
    return not Pk.isdisjoint(c2)
xs = [random.randrange(1, 10**12) for _ in range(20000)]
t=time.time(); a=[pl.two_step(x) is not None for x in xs]; t1=time.time()-t
t=time.time(); b=[two_exists(x) for x in xs]; t2=time.time()-t
print(len(Sl), len(P), t1, t2, a==b, sum(a))
