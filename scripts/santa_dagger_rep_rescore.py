#!/usr/bin/env python3
"""D2 step 3: frozen-policy allocator swap.  No retraining, no new teacher.

For every distinct action vector executed by any arm (anchor, bc, static, dagger, direct_expert) on a validation
puzzle in any seed's eval_rows.jsonl, replay the deterministic build (fresh Sim, one per puzzle, node-tree cache
shared across arms and seeds), allocate the SAME frozen pool with ``squeeze`` and with R8's ``schedule_squeeze``, and
verify both with ``check_program``.  Replay CPU is charged (process time of this script, ledgered per puzzle).
A puzzle is processed completely (all vectors, both allocators) or not at all; the CPU cap stops between puzzles.
Impossibility is never inferred: the record stores the verdict of the allocator only ('no fit found' when the
pressure orders did not fit; no lower-bound certificate is computed).

Run (timed lane):  flock -n /home/user/wt3/bench2.lock taskset -c 2 $PY scripts/santa_dagger_rep_rescore.py --out DIR --eval seed0=PATH seed1=PATH
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import santa_dagger_pilot as sd  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_schedule import schedule_squeeze  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.virtual_registers import squeeze  # noqa: E402


def load_eval(paths):
    """{puzzle: {tuple(actions): [(seed, arm, eval_physical)]}}, validation order preserved."""
    out, order = {}, []
    for seed, path in paths.items():
        for l in open(path):
            r = json.loads(l)
            pid = r["puzzle"]
            if pid not in out:
                out[pid] = {}
                order.append(pid)
            for x in r["rows"]:
                out[pid].setdefault(tuple(x["actions"]), []).append((seed, x["arm"], x["physical"]))
    return out, order


def allocate(puzzle, pool):
    res = {}
    t0 = time.process_time()
    try:
        p = squeeze(puzzle, pool.defs, pool.pos, {})
        if p is not None:
            check_program(puzzle, p)
        res["squeeze"] = {"len": None if p is None else len(p), "error": None if p is not None else "no fit found",
                          "cpu": time.process_time() - t0}
    except Exception as e:  # noqa: BLE001
        res["squeeze"] = {"len": None, "error": repr(e)[:120], "cpu": time.process_time() - t0}
    t0 = time.process_time()
    info = {}
    try:
        p = schedule_squeeze(puzzle, pool.defs, pool.pos, info)
        if p is not None:
            check_program(puzzle, p)
        res["schedule_squeeze"] = {"len": None if p is None else len(p), "error": None if p is not None else "no fit found",
                                   "cpu": time.process_time() - t0,
                                   "info": {k: info.get(k) for k in ("base_exact", "base_len", "new_exact", "new_len", "used",
                                                                        "peak_new", "closure", "n_orders", "rebuilds_new")}}
    except Exception as e:  # noqa: BLE001
        res["schedule_squeeze"] = {"len": None, "error": repr(e)[:120], "cpu": time.process_time() - t0}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--eval", nargs="+", required=True, help="seedLABEL=path/to/eval_rows.jsonl")
    ap.add_argument("--cap", type=float, default=600.0, help="cumulative CPU cap for this stage (ledger + this process)")
    ap.add_argument("--max-puzzles", type=int, default=99)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    paths = dict(x.split("=", 1) for x in a.eval)
    ev, order = load_eval(paths)
    P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    rows_f, led_f = out / "rescore_rows.jsonl", out / "rescore_ledger.jsonl"
    done = {json.loads(l)["puzzle"] for l in open(rows_f)} if rows_f.exists() else set()
    spent = sum(json.loads(l)["cpu"] for l in open(led_f)) if led_f.exists() else 0.0
    n = 0
    for pid in order:
        if pid in done:
            continue
        if n >= a.max_puzzles:
            break
        if spent + (time.process_time() - T0) > a.cap:
            print("CPU cap reached; stopping between complete puzzles", flush=True)
            break
        c0 = time.process_time()
        p = P[pid]
        sim = sd.Sim()
        sim.trace = set()
        recs = []
        for acts, who in ev[pid].items():
            node = sim.root(p)
            path = [(node.shash, [float(x) for x in node.obs]) if not node.terminal else None]
            for a_ in acts:
                node = sim.child(node, a_)
                path.append((node.shash, [float(x) for x in node.obs]) if not node.terminal else None)
            assert node.terminal
            rec = {"actions": list(acts), "who": [list(w) for w in who], "virtual": node.virtual(),
                   "state_path": [x[0] for x in path if x], "obs_path": [x[1] for x in path if x],
                   "eval_physical": sorted({w[2] for w in who})}
            rec.update(allocate(p, node.pool))
            recs.append(rec)
        cpu = time.process_time() - c0
        with open(rows_f, "a") as fh:
            fh.write(json.dumps({"puzzle": pid, "vectors": recs, "cpu": round(cpu, 2), "standalone_build_cpu": round(sim.traced_cpu(), 2)}) + "\n")
        with open(led_f, "a") as fh:
            fh.write(json.dumps({"puzzle": pid, "cpu": round(cpu, 2)}) + "\n")
        print(pid, "vectors", len(recs), "cpu", round(cpu, 1),
              [(r["squeeze"]["len"], r["schedule_squeeze"]["len"]) for r in recs], flush=True)
        n += 1


T0 = time.process_time()
if __name__ == "__main__":
    main()
