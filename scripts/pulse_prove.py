"""Per-puzzle certified lower bounds from the exact relaxed helper oracle (plan R2, U2 exit).

For each puzzle: query (starts, free = goals = distinct targets), iterative deepening under a wall
cap. Lower bound L = n + (exhausted + 1), n = distinct targets absent from the starts; a puzzle is
*proved optimal* when L equals the verified length of the incumbent program. A relaxed witness
with fewer helpers than the incumbent is scheduled with virtual_registers.squeeze and replayed;
only a verified shorter program counts as an improvement.

    PYTHONPATH=src python scripts/pulse_prove.py --seconds 5 --out submissions/pulse-prove.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.helper_pulse import decide  # noqa: E402
from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.pulse_types import FEASIBLE, Limits, Query  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.virtual_registers import squeeze  # noqa: E402


def prove(p, incumbent, seconds, kmax, bound=None):
    starts = frozenset(p.starting_values)
    T = frozenset(p.targets)
    q = Query(starts, T, T, p.value_limit)
    n = q.n_writes
    U = len(incumbent)
    k = min(kmax, U - n - 1)          # only budgets that would beat the incumbent matter
    row = dict(id=p.id, n=n, U=U)
    if k < 0:
        row.update(L=n, exhausted=-1, status="incumbent_at_mandatory", proved=(U == n))
        return row, None
    t0 = time.monotonic()
    d = decide(q, k, Limits.seconds(seconds), bound=bound)
    L = n + d.exhausted + 1
    if d.status == "infeasible":
        L = max(L, U)  # every budget below the incumbent excluded
    row.update(L=L, exhausted=d.exhausted, status=d.status, seconds=round(time.monotonic() - t0, 3),
               nodes=d.stats.get("nodes"), closures=d.stats.get("closures"), proved=(L == U))
    better = None
    if d.status == FEASIBLE:
        defs = {r.result: (r.op, r.left, r.right) for r in d.recipes}
        pos = {r.result: i for i, r in enumerate(d.recipes)}
        prog = squeeze(p, defs, pos)
        if prog is not None:
            check_program(p, prog)
            row["witness_len"] = len(prog)
            if len(prog) < U:
                better = [tuple(i) for i in prog]
        else:
            row["witness_len"] = None
            row["sched_fail"] = True
    return row, better


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=str(ROOT / "data/puzzles.csv"))
    ap.add_argument("--base", default=str(ROOT / "submissions/v18.csv"))
    ap.add_argument("--set", default=None, help="optional subset csv (id column)")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--kmax", type=int, default=12)
    ap.add_argument("--bound", default=None, help="optional: layers|subsets|both (santa.pulse_bounds)")
    ap.add_argument("--out", default=str(ROOT / "submissions/pulse-prove.jsonl"))
    ap.add_argument("--improved-csv", default=None)
    a = ap.parse_args()
    P = load_puzzles(a.puzzles)
    if a.set:
        want = {r["id"] for r in csv.DictReader(open(a.set))}
        P = [p for p in P if p.id in want]
    base = load_submission(a.base)
    bound = None
    if a.bound:
        from santa import pulse_bounds
        bound = pulse_bounds.make_bound(a.bound)
    out = open(a.out, "w")
    better_all = {}
    sumL = sumU = proved = 0
    for i, p in enumerate(P):
        check_program(p, base[p.id])
        row, better = prove(p, base[p.id], a.seconds, a.kmax, bound)
        if better:
            better_all[p.id] = better
            row["improved_to"] = len(better)
        out.write(json.dumps(row) + "\n")
        out.flush()
        sumL += row["L"]
        sumU += row["U"]
        proved += bool(row["proved"])
        if (i + 1) % 50 == 0:
            print(f"{i + 1}/{len(P)} sum L {sumL} sum U {sumU} proved {proved} improved {len(better_all)}",
                  flush=True)
    print(f"done: {len(P)} puzzles, certified sum L = {sumL}, incumbent sum U = {sumU}, "
          f"proved optimal {proved}, improved {len(better_all)}")
    if a.improved_csv and better_all:
        full = dict(base)
        full.update(better_all)
        write_submission(a.improved_csv, full)


if __name__ == "__main__":
    main()
