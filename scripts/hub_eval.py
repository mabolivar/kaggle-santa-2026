"""Lever 2 (hub dissolution, cheap variant): flag puzzles and compare arms against a same-time LNS control.

    python3 scripts/hub_eval.py flag --out flagged.jsonl            # pre, Planner cmin, splice ceiling per puzzle
    python3 scripts/hub_eval.py run --ids ... --arms splice ctrl --time 60 --out rows.jsonl
    python3 scripts/hub_eval.py merge --rows rows.jsonl --out submissions/v16_hub.csv   # min(base, arms)

Arms (each gets `--time` seconds in total, same seed, after one value_lns warmup):
  construct  hub_fix.fix: greedy rebuild from a short prefix chain, then value_lns
  splice     hub_fix.fix_splice: Planner chain spliced into v16, then value_lns
  ctrl       value_lns.improve(v16)
Rows hold the programs, so the best per puzzle can be merged into a submission later.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import hub_fix, value_lns  # noqa: E402
from santa.cheapest_next import tree_cost  # noqa: E402
from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.solver import Planner  # noqa: E402
from santa.verify import check_program  # noqa: E402


def flag(puzzles, base, out):
    with open(out, "w") as f:
        for p in puzzles:
            prog = base[p.id]
            starts = set(p.starting_values)
            _, _, priv = hub_fix.private_cones(p, prog)
            pl = Planner(starts, p.value_limit, budget=3000, beam=3)
            costs = {t: tree_cost(pl.plan(t)) for t in set(p.targets) - starts}
            cmin = min(costs.values()) if costs else 0
            ceil = max((priv.get(t, 0) - c for t, c in costs.items()), default=0)
            f.write(json.dumps(dict(id=p.id, n=len(prog), pre=hub_fix.prefix_len(p, prog), cmin=cmin,
                                    ceiling=ceil)) + "\n")


def run(puzzles, base, ids, arms, T, seed, out):
    ps = {p.id: p for p in puzzles}
    value_lns.warmup(ps[ids[0]], base[ids[0]])
    for pid in ids:
        p, b = ps[pid], base[pid]
        row = dict(id=pid, v16=len(b), pre=hub_fix.prefix_len(p, b))
        for arm in arms:
            st: dict = {}
            t0 = time.time()
            if arm == "construct":
                prog = hub_fix.fix(p, b, time_limit=T, seed=seed, biases=(0.0, 2.0, 5.0), stats=st)
            elif arm == "splice":
                prog = hub_fix.fix_splice(p, b, time_limit=T, seed=seed, stats=st)
            else:
                prog = value_lns.improve(p, [b], time_limit=T, seed=seed)
            check_program(p, prog)
            row[arm] = len(prog)
            row[arm + "_s"] = round(time.time() - t0, 1)
            row[arm + "_info"] = st
            row[arm + "_prog"] = [list(i) for i in prog]
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps({k: v for k, v in row.items() if not k.endswith("_prog")}), flush=True)


def merge(puzzles, base, rows, out):
    from santa.io import write_submission
    from santa.verify import score_submission
    best = dict(base)
    ps = {p.id: p for p in puzzles}
    for path in rows:
        for line in open(path):
            r = json.loads(line)
            for k, v in r.items():
                if k.endswith("_prog"):
                    prog = [tuple(i) for i in v]
                    check_program(ps[r["id"]], prog)
                    if len(prog) < len(best[r["id"]]):
                        best[r["id"]] = prog
    total = score_submission(puzzles, best)       # check_program on every puzzle
    write_submission(out, best)
    print(f"base {sum(len(base[p.id]) for p in puzzles)} -> {total}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("flag", "run", "merge"))
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--base", default="submissions/v16.csv")
    ap.add_argument("--ids", nargs="+")
    ap.add_argument("--arms", nargs="+", default=["splice", "ctrl"])
    ap.add_argument("--time", type=float, default=60.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rows", nargs="+", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    puzzles = load_puzzles(a.puzzles)
    base = load_submission(a.base)
    if a.cmd == "flag":
        flag(puzzles, base, a.out)
    elif a.cmd == "merge":
        merge(puzzles, base, a.rows, a.out)
    else:
        run(puzzles, base, a.ids, a.arms, a.time, a.seed, a.out)


if __name__ == "__main__":
    main()
