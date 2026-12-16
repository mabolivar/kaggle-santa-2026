"""Planted-structure scan (report/direction_review.md, step 3).  python scripts/structure_scan.py out.json

Per target t (non-start), tests against the other targets / starts of the same puzzle:
  rel2   best 2-term relation q*t - p*u = e over continued-fraction convergents of t/u (u another target or start):
         score = log2(min(t,u)) - log2(q) - log2(max(|e|,1)).  Random pairs give score ~ log2(partial quotient).
         flag: score >= 16 with q <= 2^20.  Subsumes exact multiples, near pairs and t = k*u +- r.
  rel3   t = u +- w +- e or t = u*w +- e with u, w targets/starts and |e| at least 20 bits below t.
  gcd    gcd(t, u) >= 2^12 for another target u, t not a multiple of u nor u of t.
  smooth bits of t removed by primes < 2^16, as a fraction of bits(t), >= 0.5.
  d3     exact min number of new values (1, 2, 3, else 4+) to derive t from starts + all other targets.
Null: same puzzles with each target replaced by a uniform random integer of the same bit length.
"""
from __future__ import annotations

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from decompose import marginal  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

PR = [p for p in range(2, 1 << 16) if all(p % d for d in range(2, int(p ** 0.5) + 1))]
PRA = np.array(PR, dtype=np.int64)


def rel2(t, u):
    a, b = (t, u) if t > u else (u, t)
    best = -99.0
    p0, q0, p1, q1 = 0, 1, 1, 0
    x, y = a, b
    while y and q1 <= 1 << 20:
        k = x // y
        p0, q0, p1, q1 = p1, q1, k * p1 + p0, k * q1 + q0
        x, y = y, x - k * y
        if q1 > 1 << 20:
            break
        e = abs(q1 * a - p1 * b)
        best = max(best, math.log2(b) - math.log2(q1) - math.log2(max(e, 1)))
    return best


def smooth_frac(t):
    d = PRA[t % PRA == 0]
    r = t
    for p in d:
        p = int(p)
        while r % p == 0:
            r //= p
    return 1 - math.log2(r) / math.log2(t) if t > 1 else 1.0


def scan(starts, targets, limit):
    S = set(starts)
    T = [t for t in targets if t not in S]
    A = sorted(set(T) | S)
    out = []
    Aarr = np.array(A, dtype=np.int64)
    for t in T:
        oth = [u for u in A if u != t and u > 1]
        r2 = max((rel2(t, u) for u in oth), default=-99)
        g = any(math.gcd(t, u) >= 4096 and t % u and u % t for u in T if u != t)
        thr = max(1, t >> 20)
        r3 = False
        o = np.array(oth, dtype=np.int64)
        if len(o):
            cands = [o[:, None] + o[None, :], np.abs(o[:, None] - o[None, :])]
            f = o.astype(float)[:, None] * o.astype(float)[None, :]
            cands.append(np.where(f < 4e18, o[:, None] * np.where(f < 4e18, o[None, :], 1), 0))
            for c in cands:
                c = c[np.triu_indices(len(o), 1)]
                if (np.abs(c - t) <= thr).any():
                    r3 = True
        d3 = marginal(t, set(A) - {t}, limit)
        out.append(dict(bits=math.log2(t), rel2=r2, rel3=bool(r3), gcd=bool(g), smooth=smooth_frac(t), d3=d3))
    return out


def main():
    rng = random.Random(0)
    res = defaultdict(list)
    sets = [("practice", load_puzzles("data/practice_puzzles.csv")), ("scored", load_puzzles("data/puzzles.csv"))]
    for name, P in sets:
        for p in P:
            fam = p.family if name == "practice" else ("independent" if max(p.starting_values) > 40 else "other")
            key = f"{name}/{fam}"
            res[key].append(scan(p.starting_values, p.targets, p.value_limit))
            if name == "practice" or rng.random() < 0.2:
                T = [t for t in p.targets if t not in p.starting_values]
                R = set()
                for t in T:
                    b = t.bit_length()
                    R.add(min(p.value_limit, rng.randrange(1 << (b - 1), 1 << b)) if b > 1 else 1)
                res[f"{name}/{fam}/null"].append(scan(p.starting_values, sorted(R), p.value_limit))
        print(name, "done", flush=True)
    json.dump(res, open(sys.argv[1], "w"))
    print(f"{'group':34s} {'puz':>4s} {'tgts':>6s} {'bits':>5s} {'rel2>=16':>8s} {'rel3':>6s} {'gcd':>6s} {'smooth':>6s}"
          f" {'d3=1':>6s} {'d3=2':>6s} {'d3=3':>6s} {'any':>6s}")
    for k in sorted(res):
        X = [x for pz in res[k] for x in pz]
        n = len(X)
        fr = lambda f: f"{sum(1 for x in X if f(x)) / n:6.1%}"
        print(f"{k:34s} {len(res[k]):4d} {n:6d} {sum(x['bits'] for x in X) / n:5.1f} {fr(lambda x: x['rel2'] >= 16):>8s}"
              f" {fr(lambda x: x['rel3'])} {fr(lambda x: x['gcd'])} {fr(lambda x: x['smooth'] >= .5)}"
              f" {fr(lambda x: x['d3'] == 1)} {fr(lambda x: x['d3'] == 2)} {fr(lambda x: x['d3'] == 3)}"
              f" {fr(lambda x: x['rel2'] >= 16 or x['rel3'] or x['gcd'] or x['smooth'] >= .5 or x['d3'] <= 3)}")


if __name__ == "__main__":
    main()
