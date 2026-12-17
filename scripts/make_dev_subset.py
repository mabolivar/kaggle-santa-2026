"""Build a small stratified "dev" subset of the scored puzzles for fast iteration (report/dev_subset.md).

Strata = puzzle class (rule-based classifier from the gap analysis) x mean target size bin. Each stratum gets
a share of the subset proportional to its share of v18's instructions (at least 1 puzzle), picked at evenly
spaced v18-length quantiles inside the stratum. Each id carries a weight = stratum instructions / subset stratum
instructions, so  sum(weight * length)  estimates the full 1000-puzzle total.

    python scripts/make_dev_subset.py --n 80 --out subsets/dev80.csv
    python scripts/make_dev_subset.py --check subsets/dev80.csv     # compare methods: subset estimate vs full
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "research" / "scratchpad" / "gap"))

from santa.io import load_puzzles, load_submission  # noqa: E402

BINS = [0, 20, 30, 40, 50, 99]


def classify(r):  # same rules as research/scratchpad/gap/cls.py (87.5% on labelled practice puzzles)
    if r["lim_bits"] <= 8 or (r["nt"] <= 4 and r["tmax_bits"] <= 12):
        return "tiny"
    if r["logspread"] < 4.5 and r["mult"] < 0.2:
        return "independent"
    if r["tmean_bits"] < 23:
        if r["logspread"] >= 12:
            return "multiplicative"
        return "shared" if r["mult"] >= 0.4 else "mixed"
    if r["smallq"] >= 0.5 or (r["tmean_bits"] < 29.5 and r["smallq"] >= 0.3):
        return "multiplicative"
    if r["smallq"] >= 0.22 or r["near"] / max(r["nt"], 1) >= 0.12 or r["mult"] >= 0.5:
        return "shared"
    return "mixed"


def strata():
    rows = list(csv.DictReader(open(ROOT / "research/scratchpad/gap/feat_puzzles.csv")))
    out = {}
    for r in rows:
        f = {k: float(v) for k, v in r.items() if k not in ("id", "family", "lb") and v != ""}
        b = next(i for i in range(len(BINS) - 1) if BINS[i] <= f["tmean_bits"] < BINS[i + 1])
        out[r["id"]] = (classify(f), f"{BINS[b]}-{BINS[b + 1]}")
    return out


def lengths(path):
    return {k: len(v) for k, v in load_submission(path).items()}


def build(n, out):
    st = strata()
    v18 = lengths(ROOT / "submissions/v18.csv")
    groups = defaultdict(list)
    for pid, s in st.items():
        groups[s].append(pid)
    total = sum(v18.values())
    alloc = {s: max(1, round(n * sum(v18[p] for p in ids) / total)) for s, ids in groups.items()}
    rows = []
    for s, ids in sorted(groups.items()):
        ids = sorted(ids, key=lambda p: v18[p])
        k = min(alloc[s], len(ids))
        pick = [ids[int((i + 0.5) * len(ids) / k)] for i in range(k)]
        w = sum(v18[p] for p in ids) / sum(v18[p] for p in pick)
        rows += [(p, s[0], s[1], round(w, 4)) for p in pick]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "cls", "bits", "weight"])
        wr.writerows(rows)
    print(f"wrote {out}: {len(rows)} puzzles in {len(groups)} strata")


def check(path):
    sub = list(csv.DictReader(open(path)))
    W = {r["id"]: float(r["weight"]) for r in sub}
    ref = lengths(ROOT / "submissions/v16.csv")
    cands = ["v18", "v16", "v14", "vr128", "detlns_dagger", "detlns_dagger2", "bd_search", "mitm_fast", "star_match"]
    print(f"{'method':16} {'full':>8} {'subset est':>10} {'err':>6} | {'full vs v16':>11} {'subset vs v16':>13}")
    fr = sum(ref.values())
    sr = sum(W[p] * ref[p] for p in W)
    for c in cands:
        f = ROOT / f"submissions/{c}.csv"
        if not f.exists():
            continue
        L = lengths(f)
        if len(L) < 1000:
            continue
        full = sum(L.values())
        est = sum(W[p] * L[p] for p in W)
        print(f"{c:16} {full:8d} {est:10.0f} {100 * (est - full) / full:+5.1f}% | "
              f"{100 * (full - fr) / fr:+10.1f}% {100 * (est - sr) / sr:+12.1f}%")
    print(f"subset raw instructions (v18): {sum(lengths(ROOT / 'submissions/v18.csv')[p] for p in W)} "
          f"over {len(W)} puzzles")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=80)
    ap.add_argument("--out", default=str(ROOT / "subsets/dev80.csv"))
    ap.add_argument("--check", default=None)
    a = ap.parse_args()
    if a.check:
        check(a.check)
    else:
        build(a.n, a.out)
        check(a.out)
