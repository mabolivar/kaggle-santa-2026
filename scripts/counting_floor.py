"""Counting floor (HEURISTIC, typical-case, not a proof) and bits-per-instruction table.

    python scripts/counting_floor.py [submission.csv ...]

Model: targets uniform on a range of size R. A program of length L from k starts has at most
prod_i (2 m_i^2 + 1) * e_i value outcomes (m_i = min(48, k + i - 1) defined registers; e_i = 48 destination choices
once the registers are full) and covers at most C(L + k, n) target sets. All but 2^-10 of instances need
sum_i log2(cap_i) + log2 C(L + k, n) >= log2 C(R, n) - 10.
  A: with the destination factor (the valid count)          B: without it (value-set view, ~12.2 bits/instruction)
R = largest target ("max") or largest - smallest + 1 ("span").
"""
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from santa.io import load_puzzles, load_submission  # noqa: E402

lg = math.log2


def lC(n, k):
    """log2 C(n, k), exact enough for n up to 1e18 (Python ints, no lgamma cancellation)."""
    if not 0 <= k <= n:
        return 0.0
    return sum(lg(n - i) for i in range(k)) - math.lgamma(k + 1) / math.log(2)


def floor(k, n, R, dest):
    H = lC(R, n) - 10
    cap, L = 0.0, 0
    while L < n or cap + lC(L + k, n) < H:
        L += 1
        m = min(48, k + L - 1)
        cap += lg(2 * m * m + 1) + (lg(48) if dest and m == 48 else 0)
    return L


P = load_puzzles("data/puzzles.csv")
subs = {Path(f).stem: load_submission(f) for f in sys.argv[1:]}
rows = defaultdict(lambda: defaultdict(float))
for p in P:
    T = [t for t in p.targets if t not in p.starting_values]
    if not T:
        continue
    k, n = len(p.starting_values), len(T)
    mb = sum(lg(t) for t in T) / n
    b = next(f"[{lo},{hi})" for lo, hi in ((0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 70)) if lo <= mb < hi)
    fam = "independent" if max(p.starting_values) > 40 else "other"
    for key in (fam + " " + b, fam + " all", "all " + b, "all all"):
        r = rows[key]
        r["puz"] += 1
        r["n"] += n
        r["bits"] += sum(lg(t) for t in T)
        r["A_max"] += floor(k, n, max(T), True)
        r["A_span"] += floor(k, n, max(T) - min(T) + 1, True)
        r["B_max"] += floor(k, n, max(T), False)
        r["B_span"] += floor(k, n, max(T) - min(T) + 1, False)
        for s, d in subs.items():
            r[s] += len(d[p.id])
print(f"{'group':22s} {'puz':>4s} {'tgts':>6s} {'bits':>8s} {'A_max':>7s} {'A_span':>7s} {'B_max':>7s} {'B_span':>7s} "
      + " ".join(f"{s:>9s} {'b/ins':>5s}" for s in subs))
for key in sorted(rows):
    r = rows[key]
    print(f"{key:22s} {r['puz']:4.0f} {r['n']:6.0f} {r['bits']:8.0f} {r['A_max']:7.0f} {r['A_span']:7.0f} {r['B_max']:7.0f} "
          f"{r['B_span']:7.0f} " + " ".join(f"{r[s]:9.0f} {r['bits'] / r[s]:5.2f}" for s in subs))
