"""Evaluate programs on the main evaluation set (subsets/dev80.csv; see report/dev_subset.md).

    # 1. puzzles file for the dev set (once), so any solver can run on it:
    python scripts/eval_dev.py --write-puzzles            # -> data/dev80_puzzles.csv
    python scripts/solve.py --puzzles data/dev80_puzzles.csv --policies NAME --workers 4 --timeout T --out submissions/dev_NAME.csv

    # 2. score one or more CSVs (full or dev-only) against the v18 baseline:
    python scripts/eval_dev.py submissions/dev_NAME.csv [more.csv ...] [--set subsets/dev30.csv] [--base submissions/v18.csv]

Prints, per CSV: verified programs, raw total on the dev ids, the weighted estimate of the full 1000-puzzle total,
the change vs the baseline, wins/ties/losses, and the change per puzzle class. Every program is replayed with
check_program; an invalid or missing program counts as the baseline's (and is reported).
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.verify import check_program  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csvs", nargs="*")
    ap.add_argument("--set", default=str(ROOT / "subsets/dev80.csv"))
    ap.add_argument("--base", default=str(ROOT / "submissions/v18.csv"))
    ap.add_argument("--puzzles", default=str(ROOT / "data/puzzles.csv"))
    ap.add_argument("--write-puzzles", action="store_true")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.set)))
    W = {r["id"]: float(r["weight"]) for r in rows}
    C = {r["id"]: r["cls"] for r in rows}
    name = Path(a.set).stem

    if a.write_puzzles:
        src = list(csv.reader(open(a.puzzles)))
        out = ROOT / f"data/{name}_puzzles.csv"
        with open(out, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(src[0])
            wr.writerows(r for r in src[1:] if r[0] in W)
        print(f"wrote {out} ({len(W)} puzzles)")
        return

    P = {p.id: p for p in load_puzzles(a.puzzles) if p.id in W}
    base = load_submission(a.base)
    B = {pid: check_program(P[pid], base[pid]) for pid in W}
    est_b = sum(W[p] * B[p] for p in W)
    print(f"set {name}: {len(W)} puzzles; baseline {Path(a.base).name}: raw {sum(B.values())}, "
          f"weighted estimate {est_b:,.0f}")
    for path in a.csvs:
        sub = load_submission(path)
        L, bad, missing = {}, [], []
        for pid in W:
            if pid not in sub:
                missing.append(pid)
                L[pid] = B[pid]
                continue
            try:
                L[pid] = check_program(P[pid], sub[pid])
            except Exception:
                bad.append(pid)
                L[pid] = B[pid]
        est = sum(W[p] * L[p] for p in W)
        w = sum(L[p] < B[p] for p in W)
        lo = sum(L[p] > B[p] for p in W)
        print(f"\n{Path(path).name}: raw {sum(L.values())} vs {sum(B.values())}; estimate {est:,.0f} "
              f"({100 * (est - est_b) / est_b:+.2f}% vs baseline); W/T/L {w}/{len(W) - w - lo}/{lo}"
              + (f"; {len(missing)} missing" if missing else "") + (f"; {len(bad)} INVALID" if bad else ""))
        by = defaultdict(lambda: [0.0, 0.0])
        for p in W:
            by[C[p]][0] += W[p] * L[p]
            by[C[p]][1] += W[p] * B[p]
        print("  by class: " + ", ".join(f"{c} {100 * (x - y) / y:+.1f}%" for c, (x, y) in sorted(by.items())))
        mn = {p: min(L[p], B[p]) for p in W}
        print(f"  per-puzzle min with baseline: estimate {sum(W[p] * mn[p] for p in W):,.0f} "
              f"({100 * (sum(W[p] * mn[p] for p in W) - est_b) / est_b:+.2f}%)")


if __name__ == "__main__":
    main()
