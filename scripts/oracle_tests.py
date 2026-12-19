"""Behavioural test set for cost-to-go oracles (report/oracle_tests.md).

Each case is (available values V, target t, witness length L): a program of L instructions from V to t is known
by construction, so the true cost is <= L. A good oracle should
  * price a case at <= L (it "sees" the cheap structure), and
  * rank cases by L, not by the size of t (cases of equal size but different L must get different prices).

Families (all with t < 2^60):
  prod      t = a*b +- c                     a, b, c in V                              L = 2
  bal2      t = (a*b +- c)*(d*e +- f) +- g   two half-size factors                    L = 6
  bal3      t = bal2-like Z, then Z*(h*i +- j) +- k                                    L = 10
  square    t = s^(2^k) +- c                 repeated squaring                          L = k + 1
  horner    t = ((((a*x + b)*x + c)*x + d)...) small radix x in V, n digits            L = 2n
  shared    two targets t1 = H*d +- e, t2 = H*f +- g with H = a*b +- c; the oracle prices t1, its plan is
            materialised, then t2 is priced: joint witness L = 6 (H once)

Oracles compared:
  split  split_beam.plan_target (full beam, width 8): the new oracle
  bits   bits(t) / 7 (the old bit-count cost-to-go, scaled to split_beam's beta)
  h      distance_oracle.DistanceOracle.h (radix oracle)

  h_st     the same radix oracle as split_beam can afford it (ctg="h"): table from the 3 starts only, the other
           values of V passed as available (equals h in the sparse pool)

    python scripts/oracle_tests.py [--n 40] [--seed 0] [--extra 60] [--opts 'sq=1,ladder=1,sparse=4000,ctg="h"']

--opts are split_beam options (report/oracle_fixes.md): Pool kwargs sq / ladder / sparse and the leftover
estimate ctg ("bits", "h", "minh"). "built" = instructions actually materialised (checks the pricing).
"""
from __future__ import annotations

import argparse
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.distance_oracle import DistanceOracle  # noqa: E402
from santa.io import Puzzle  # noqa: E402
from santa.split_beam import Pool, RadixCtg, materialise, plan_target  # noqa: E402

LIMIT = (1 << 60) - 1


def pm(rng, x, c):
    return x + c if rng.random() < 0.5 or x <= c else x - c


EXTRA = 0


def gen(fam, rng):
    """Return (V, targets, L) or None if out of range. With --extra n, n unrelated values (up to 2^24) are
    added to V after the witness is built from the 3 starts, like a pool that already holds other helpers."""
    V = sorted({rng.randrange(2, 400) for _ in range(3)})
    g = _gen(fam, rng, V)
    if g is None:
        return g
    V2, ts, L = g
    if not EXTRA:
        return V2, ts, L, V
    return sorted(set(V2) | {rng.randrange(2, 1 << 24) for _ in range(EXTRA)}), ts, L, V


def _gen(fam, rng, V):
    pick = lambda: rng.choice(V)  # noqa: E731
    if fam == "prod":
        return V, [pm(rng, pick() * pick(), pick())], 2
    if fam == "bal2":
        X = pm(rng, pick() * pick(), pick())
        Y = pm(rng, pick() * pick(), pick())
        return V, [pm(rng, X * Y, pick())], 6
    if fam == "bal3":
        X = pm(rng, pick() * pick(), pick())
        Y = pm(rng, pick() * pick(), pick())
        Z = pm(rng, X * Y, pick())
        W = pm(rng, pick() * pick(), pick())
        return V, [pm(rng, Z * W, pick())], 10
    if fam == "square":
        s = pick()
        k = rng.choice([2, 3])
        t = s ** (2 ** k)
        if t > LIMIT // 2:
            return None
        return V, [pm(rng, t, pick())], k + 1
    if fam == "horner":
        x = pick()
        n = max(2, min(8, int(56 / math.log2(x))))
        t = pick()
        for _ in range(n - 1):
            t = t * x + pick()
        return V, [t], 2 * (n - 1)
    if fam == "shared":
        H = pm(rng, pick() * pick(), pick())
        t1 = pm(rng, H * pick() * pick(), pick())
        t2 = pm(rng, H * pick() * pick(), pick())
        if t1 == t2:
            return None
        return V, [t1, t2], 8          # H (2) + t1 (3: H*d, *e, +-g) + t2 (3)
    raise ValueError(fam)


OPTS: dict = {}


def split_cost(V, targets):
    """(planned cost, instructions built) for the targets in sequence, or (None, None)."""
    o = dict(OPTS)
    ctg = o.pop("ctg", "bits")
    pz = Puzzle("t", tuple(V), tuple(targets), LIMIT)
    pool = Pool(pz, 128, **o)
    if ctg in ("h", "minh"):
        pool.ctg = RadixCtg(pz, ctg, 7.0)
    total = built = 0
    for t in targets:
        if pool.dirty:
            pool.build()
        c, steps = plan_target(pool, t, width=8)
        if steps is None:
            return None, None
        total += c
        new = materialise(pool, steps)
        built += len(set(new))
        pool.touch(new + [t])
    return total, built


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--extra", type=int, default=0)
    ap.add_argument("--opts", default="")
    a = ap.parse_args()
    global EXTRA
    EXTRA = a.extra
    OPTS.update(eval("dict(" + a.opts + ")"))
    rng = random.Random(a.seed)
    fams = ["prod", "square", "bal2", "bal3", "horner", "shared"]
    rows = []
    for fam in fams:
        k = 0
        while k < a.n:
            g = gen(fam, rng)
            if g is None:
                continue
            V, ts, L, S = g
            if any(t <= 0 or t > LIMIT or t in V for t in ts):
                continue
            t0 = time.time()
            sc, built = split_cost(V, ts)
            dt = time.time() - t0
            bits = sum(t.bit_length() for t in ts) / 7.0
            do = DistanceOracle(tuple(V), LIMIT)
            h = sum(do.h(t) for t in ts)
            dst = DistanceOracle(tuple(S), LIMIT)
            hst = sum(dst.h(t, avail=V) for t in ts)
            rows.append((fam, L, sc, bits, h, max(t.bit_length() for t in ts), dt, built, hst))
            k += 1
    print(f"{'family':8} {'n':>3} {'L':>4} {'tbits':>5} | {'split<=L':>8} {'split':>6} {'built':>6} {'excess':>6} "
          f"{'fail':>4} | {'bits':>5} {'h':>5} {'h<=L':>5} {'h_st':>5} | {'s/case':>6}")
    for fam in fams:
        R = [r for r in rows if r[0] == fam]
        ok = [r for r in R if r[2] is not None]
        n = len(R)
        within = sum(r[2] <= r[1] for r in ok)
        ms = sum(r[2] for r in ok) / max(1, len(ok))
        ex = sum(r[2] - r[1] for r in ok) / max(1, len(ok))
        mb = sum(r[7] for r in ok) / max(1, len(ok))
        print(f"{fam:8} {n:3d} {R[0][1]:4d} {sum(r[5] for r in R) / n:5.1f} | {within / n:8.0%} {ms:6.2f} {mb:6.2f} "
              f"{ex:+6.2f} {n - len(ok):4d} | {sum(r[3] for r in R) / n:5.2f} {sum(r[4] for r in R) / n:5.1f} "
              f"{sum(r[4] <= r[1] for r in R) / n:5.0%} {sum(r[8] for r in R) / n:5.1f} | {sum(r[6] for r in R) / n:6.2f}")
    # ranking: does each oracle order cases by witness length within similar target size?
    import itertools
    def agree(idx):
        good = tot = 0
        for x, y in itertools.combinations([r for r in rows if r[2] is not None], 2):
            if x[1] == y[1] or abs(x[5] - y[5]) > 4:
                continue
            tot += 1
            dx, dy = x[idx] - y[idx], x[1] - y[1]
            good += (dx * dy > 0) + 0.5 * (dx == 0)
        return good / max(1, tot), tot
    for name, idx in (("split", 2), ("bits", 3), ("h", 4), ("h_st", 8)):
        p, tot = agree(idx)
        print(f"pairwise rank agreement with witness L (|tbits diff| <= 4): {name:5} {p:.2f} over {tot} pairs")


if __name__ == "__main__":
    main()
