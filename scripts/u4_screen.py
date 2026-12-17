"""Milestone 12 U4 shared-helper screen (opt-in; the default solver is untouched).

Per puzzle, from identical starting pools:
  LA128  split_beam_la.construct_la(K=128)                (control)
  U4     shared_helpers.construct_shared(K=128)           (equals LA128 when no bundle is scheduled)
  LA96   split_beam_la.construct_la(K=96)                 (second member of the existing solve_la portfolio)
Each is allocated with virtual_registers.squeeze and verified by check_program. Then identical LNS
(value_lns.improve, same seconds and seed) runs on LA128, LA96 and U4. When U4 built exactly the same
DAG as LA128, its LNS result is LA128's (same input, no extra noise). Portfolios:
  U4 portfolio  = min(LNS(LA128), LNS(U4))     (keeps the original beam branch)
  LA portfolio  = min(LNS(LA128), LNS(LA96))   (existing solve_la portfolio; similar CPU)
Rows (JSONL): virtual DAG sizes, allocated lengths, post-LNS lengths, CPU per stage, U4 counters, errors.

    PYTHONPATH=src python3 scripts/u4_screen.py --set subsets/dev80.csv --lns 10 --workers 4 --out FILE
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def run_one(args):
    pid, lns, seed = args
    from santa.io import load_puzzles
    from santa.shared_helpers import allocate, construct_shared
    from santa.split_beam_la import construct_la
    from santa.value_lns import improve
    from santa.verify import check_program
    p = {q.id: q for q in load_puzzles(ROOT / "data" / "puzzles.csv")}[pid]
    row = {"id": pid, "errors": {}}
    progs, defs = {}, {}
    for name, fn in (("LA128", lambda: construct_la(p, 128)),
                     ("U4", lambda: construct_shared(p, 128, stats=row.setdefault("u4", {}),
                                                     log=row.setdefault("u4_log", []))),
                     ("LA96", lambda: construct_la(p, 96))):
        t = time.process_time()
        try:
            pool = fn()
            prog = allocate(p, pool)
            row[name + "_dag"] = len(pool.defs)
            row[name + "_alloc"] = None if prog is None else len(prog)
            if prog is not None:
                progs[name] = prog
                defs[name] = (pool.defs, pool.pos)
        except Exception as e:  # noqa: BLE001
            row["errors"][name] = repr(e)[:200]
        row[name + "_cpu"] = round(time.process_time() - t, 3)
    row["U4_identical"] = "U4" in defs and "LA128" in defs and defs["U4"] == defs["LA128"]
    for name in ("LA128", "LA96", "U4"):
        if name not in progs:
            continue
        if name == "U4" and row["U4_identical"] and "LA128_lns" in row:
            row["U4_lns"], row["U4_lns_cpu"] = row["LA128_lns"], 0.0
            continue
        t = time.process_time()
        try:
            out = improve(p, [progs[name]], time_limit=lns, seed=seed)
            check_program(p, out)
            row[name + "_lns"] = len(out)
        except Exception as e:  # noqa: BLE001
            row["errors"][name + "_lns"] = repr(e)[:200] + traceback.format_exc()[-200:]
        row[name + "_lns_cpu"] = round(time.process_time() - t, 3)
    return row


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=str(ROOT / "subsets/dev80.csv"))
    ap.add_argument("--lns", type=float, default=10.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    ids = [r["id"] for r in csv.DictReader(open(a.set))]
    done = set()
    if Path(a.out).exists():
        done = {json.loads(line)["id"] for line in open(a.out)}
    todo = [(i, a.lns, a.seed) for i in ids if i not in done]
    ctx = mp.get_context("fork")
    with ctx.Pool(a.workers, maxtasksperchild=1) as pool, open(a.out, "a") as f:
        for row in pool.imap_unordered(run_one, todo):
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(row["id"], {k: row.get(k) for k in ("LA128_alloc", "U4_alloc", "LA96_alloc", "LA128_lns",
                                                     "U4_lns", "LA96_lns")}, row["errors"] or "", flush=True)


if __name__ == "__main__":
    main()
