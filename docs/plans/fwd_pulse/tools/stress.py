import random, sys, time
sys.path[:0] = ["src", "tests"]
from santa.fwd_pulse import search
from pulse_reference import relaxed_writes
rng = random.Random(20261218)
bad = n = 0; t0 = time.process_time()
while time.process_time() - t0 < 240:
    lim = rng.randint(12, 40)
    S = set(rng.sample(range(1, lim + 1), rng.randint(1, 3)))
    T = set(rng.sample([v for v in range(1, lim + 1) if v not in S], rng.randint(1, 4)))
    ref = relaxed_writes(set(S), set(T), lim, max_depth=7)
    if ref is None: continue
    for kw in (dict(), dict(completion=False), dict(dive=1, R=1), dict(dominance=False, canonical=True, lb=False)):
        r = search(frozenset(S), frozenset(T), lim, **kw)
        capped = search(frozenset(S), frozenset(T), lim, cap_s=0.002, **kw)
        ok = r.U == ref == r.L and r.tag == "proved" and capped.L <= ref and (capped.U is None or capped.U >= ref)
        # replay program
        have = set(S)
        for op, x, y, v in r.program:
            assert x in have and y in have and 0 < v <= lim, (op, x, y, v); have.add(v)
        ok = ok and T <= have and len(r.program) == r.U
        n += 1
        if not ok:
            bad += 1; print("BAD", S, T, lim, kw, ref, r.U, r.L, capped.U, capped.L)
print("checks", n, "bad", bad)
