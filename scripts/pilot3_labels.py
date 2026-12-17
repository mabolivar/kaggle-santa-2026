#!/usr/bin/env python3
"""Pilot3 D3 driver (isolated venv python, no installs, no fitting).

  run      reprice the observed labelled training states (frozen puzzle order), one complete puzzle at a time
  cases    previously exposed validation case studies (practice_0121, practice_0113), kept separate
  (analysis lives in scripts/pilot3_labels_report.py)

Timed runs: flock -n /home/user/wt3/bench2.lock taskset -c 2 $PY scripts/pilot3_labels.py run --puzzles ...  (lane 3 alike)
Env: OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pilot3_labels as pl  # noqa: E402
from santa import santa_dagger_pilot as sd  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

OUT = ROOT / "docs/plans/pilot3_labels-data"
SRC = {0: ROOT / "docs/plans/santa_dagger_pilot-data", 1: ROOT / "docs/plans/santa_dagger_rep-data/seed1"}
CAP = 900.0
# frozen priority order = order of first use in pilot D (demo, round 1, round 2); one complete puzzle at a time
ORDER = ["practice_0188", "practice_0052", "practice_0058", "practice_0135", "practice_0023", "practice_0127",
         "practice_0075", "practice_0012", "practice_0060", "practice_0028", "practice_0180", "practice_0048"]
# case studies: validation puzzles, previously exposed, never fitted to; states (action prefixes) in frozen order
CASES = {"practice_0121": [(), (1,), (0,), (0, 0), (0, 0, 0)], "practice_0113": [(), (0,), (0, 0), (0, 0, 0)]}
CASE_STOP_CPU = 850.0       # case studies stop before a state if the ledger total would exceed this (reserve 50)
MANIFEST_HASH = "39b05cb02807b42c"


def observed_rows():
    """All labelled training rows (seed, round, arm, step record), straight from the recorded round files."""
    out = []
    for seed, base in SRC.items():
        for s in json.load(open(base / "round0_demo.json"))["steps"]:
            out.append((seed, "demo", "expert", s))
        for r in (1, 2):
            for l in open(base / f"round{r}_pairs.jsonl"):
                p = json.loads(l)
                for arm in ("static", "dagger"):
                    for s in p[arm]["steps"]:
                        out.append((seed, f"r{r}", arm, s))
    return out


def unique_states():
    """{(puzzle, key_prefix): {'rec': step, 'src': [(seed, round, arm)]}}; key_prefix = actions before the decision."""
    U = {}
    for seed, rd, arm, s in observed_rows():
        k = (s["puzzle"], tuple(s["key"][:-1]))
        U.setdefault(k, {"rec": s, "src": []})["src"].append((seed, rd, arm))
    return U


def total_cpu():
    f = OUT / "cpu_ledger.jsonl"
    return sum(json.loads(l)["cpu"] for l in open(f) if l.strip()) if f.exists() else 0.0


def ledger(stage, cpu, note=""):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "cpu_ledger.jsonl", "a") as fh:
        fh.write(json.dumps({"stage": stage, "cpu": round(cpu, 2), "note": note}) + "\n")


def done_set(f):
    return {json.loads(l)["puzzle"] for l in open(f)} if f.exists() else set()


def process_state(sim, rp, puzzle, key, rec):
    """rec = recorded step (observed state: reconstruct and verify) or None (case study: walk the prefix)."""
    row = {"puzzle": puzzle.id, "key": list(key)}
    t0 = time.process_time()
    try:
        if rec is not None:
            node = pl.reconstruct(sim, puzzle, key, rec["state"], rec["obs"])
        else:
            node = sim.root(puzzle)
            for a in key:
                node = sim.child(node, a)
            if node.terminal:
                raise pl.Unreconstructible("terminal")
    except pl.Unreconstructible as e:
        row.update(status="unreconstructible", reason=str(e))
        return row
    row.update(status="ok", state=node.shash, cands_hash=node.chash, di=node.di)
    row.update(rp.label(node))
    row["cpu"] = round(time.process_time() - t0, 3)
    return row


def stage_run(a):
    P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    U = unique_states()
    OUT.mkdir(parents=True, exist_ok=True)
    rows_f = OUT / f"rows_{a.tag}.jsonl"
    c0 = time.process_time()
    if not a.no_warmup:
        sd.Sim().root(P["practice_0038"])      # cheapest training puzzle: imports + first-call costs, ledgered
        ledger("warmup:practice_0038", time.process_time() - c0, a.tag)
    c0 = time.process_time()
    for pid in a.puzzles:
        if pid in done_set(rows_f):
            continue
        spent = total_cpu()
        if spent > CAP - 60 or time.process_time() - c0 > a.max_cpu:
            print("stopping before", pid, "spent", round(spent), flush=True)
            break
        t0 = time.process_time()
        puzzle = P[pid]
        sim = sd.Sim()
        rp = pl.Repricer(sim)
        recs = []
        for k in sorted(k for (p, k) in U if p == pid):
            u = U[(pid, k)]
            row = process_state(sim, rp, puzzle, k, u["rec"])
            row["sources"] = [list(s) for s in u["src"]]
            row["recorded"] = {"a": u["rec"]["expert"], "v": u["rec"]["values"], "state": u["rec"]["state"]}
            recs.append(row)
        cpu = time.process_time() - t0
        with open(rows_f, "a") as fh:
            fh.write(json.dumps({"puzzle": pid, "states": recs, "cpu": round(cpu, 2)}) + "\n")
        ledger(f"run:{pid}", cpu, a.tag)
        print(pid, "states", len(recs), "cpu", round(cpu, 1), flush=True)


def stage_cases(a):
    P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    rows_f = OUT / f"cases_{a.tag}.jsonl"
    c0 = time.process_time()
    for pid in a.puzzles:
        sim = sd.Sim()
        rp = pl.Repricer(sim)
        seen = {(json.loads(l)["puzzle"], tuple(json.loads(l)["key"])) for l in open(rows_f)} if rows_f.exists() else set()
        for k in CASES[pid]:
            if (pid, k) in seen:
                continue
            if total_cpu() > CASE_STOP_CPU or time.process_time() - c0 > a.max_cpu:
                print("case stop before", pid, k, round(total_cpu()), flush=True)
                return
            t0 = time.process_time()
            row = process_state(sim, rp, P[pid], k, None)
            row["cpu_state"] = round(time.process_time() - t0, 2)
            with open(rows_f, "a") as fh:
                fh.write(json.dumps(row) + "\n")
            ledger(f"case:{pid}:{list(k)}", row["cpu_state"], a.tag)
            print(pid, k, row.get("squeeze", {}).get("a"), row.get("r8", {}).get("a"), row["cpu_state"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--puzzles", nargs="+", default=ORDER)
    r.add_argument("--tag", default="a")
    r.add_argument("--max-cpu", type=float, default=780.0)
    r.add_argument("--no-warmup", action="store_true")
    c = sub.add_parser("cases")
    c.add_argument("--puzzles", nargs="+", default=list(CASES))
    c.add_argument("--tag", default="a")
    c.add_argument("--max-cpu", type=float, default=780.0)
    a = ap.parse_args()
    {"run": stage_run, "cases": stage_cases}[a.cmd](a)


if __name__ == "__main__":
    main()
