import sys, random
sys.path[:0] = ["src", "tests"]
from itertools import combinations
from pulse_reference import relaxed_writes, ordered_moves
from santa.arithmetic import pair_results
# Check: at state S with missing targets T, any legal write producing a missing target t keeps the optimum:
# V*(S) == 1 + V*(S + {t}).
V = range(1, 11); lim = 10; checked = bad = 0
def moves(S):
    out = set()
    for x in S:
        for y in S:
            for r in pair_results(x, y, lim):
                out.add(r.result)
    return out
sample = list(pair_results(3, 2, 10)); print("pair_results sample", sample[:6])
rng = random.Random(7)
for size in (1, 2, 3):
    for S in combinations(V, size):
        S = set(S)
        for m in (1, 2, 3):
            for T in combinations([v for v in V if v not in S], m):
                T = set(T)
                base = relaxed_writes(set(S), set(T), lim)
                if base is None: continue
                for t in T:
                    if t in moves(S):
                        rest = relaxed_writes(S | {t}, T, lim)
                        checked += 1
                        if rest is None or 1 + rest != base:
                            bad += 1; print("BAD", S, T, t, base, rest)
print("checked", checked, "bad", bad)
