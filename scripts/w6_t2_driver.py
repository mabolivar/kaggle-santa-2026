"""Wave 6 T2 driver: runs the frozen job order in fresh pinned subprocesses, resumable by row key.

  proof    : tiers outermost (2, 10, 30, 120 s), then pairs in pairs.json order, then actions base, alt.
             Only supported pairs are queried (unsupported/excluded pairs stay in denominators, no query).
  physical : every pair with both actions (supported and unsupported), actions base, alt.

Every job: ledger intent line (reserved CPU) -> job -> ledger line with the measured child process CPU.
An intent without a completion line (killed driver) is charged its reservation on resume. Budget guard:
cumulative ledger + reservation must stay within CAP - RESERVE. No reruns of a completed row (error rows too).
Run: env PYTHONPATH=src python scripts/w6_t2_driver.py proof|physical
"""
from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
from pathlib import Path

from santa import w6_t2 as T

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/plans/w6_t2"
LEDGER = D / "ledger.jsonl"
CAP, RESERVE = 10800.0, 1200.0
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
       "OPENBLAS_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1"}
PHYS_RESERVE = 60.0     # completion + allocator + 3 x 10 s LNS + cold start, per branch (reservation only)


def ledger_total():
    rows = T.jl_read(LEDGER)
    done = {r["job"] for r in rows if r.get("kind") == "done"}
    tot = sum(float(r.get("cpu_s", 0)) for r in rows)
    orphan = [r for r in rows if r.get("kind") == "intent" and r["job"] not in done]
    return tot, orphan


def child_cpu():
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ru.ru_utime + ru.ru_stime


def run_job(job: str, args: list, reserve: float, rows_path: Path, wall_guard: float):
    tot, _ = ledger_total()
    if tot + reserve > CAP - RESERVE:
        print(f"BUDGET STOP before {job}: ledger {tot:.1f} + {reserve} > {CAP - RESERVE}", flush=True)
        return False
    T.jl_append(LEDGER, {"label": f"intent {job}", "kind": "intent", "job": job, "cpu_s": 0.0, "reserve": reserve})
    c0 = child_cpu()
    cmd = ["taskset", "-c", "3", sys.executable, str(ROOT / "scripts/w6_t2_worker.py")] + args
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=ENV, timeout=wall_guard, cwd=ROOT)
        line = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else None
        row = json.loads(line) if line else {"error": f"no output rc={r.returncode}", "stderr": r.stderr[-2000:]}
    except subprocess.TimeoutExpired:
        row = {"error": f"wall guard {wall_guard}s exceeded (killed)"}
    used = child_cpu() - c0
    row.update(job=job, process_cpu=round(used, 4))
    T.jl_append(rows_path, row)
    T.jl_append(LEDGER, {"label": f"done {job}", "kind": "done", "job": job, "cpu_s": round(used, 4)})
    print(job, "cpu", round(used, 2), "err", row.get("error"), "cost", row.get("cost_lo"), row.get("cost_hi"),
          row.get("replayed_len"), flush=True)
    return True


def main():
    mode = sys.argv[1]
    _, orphan = ledger_total()
    for o in orphan:      # killed earlier: charge the reservation, mark done (the row is then missing -> resumed)
        T.jl_append(LEDGER, {"label": f"orphan charge {o['job']}", "kind": "done", "job": o["job"],
                             "cpu_s": o["reserve"]})
    doc = json.loads((D / "pairs.json").read_text())
    rows_path = D / ("proof_rows.jsonl" if mode == "proof" else "physical_rows.jsonl")
    have = {r["job"] for r in T.jl_read(rows_path)}
    if mode == "proof":
        for tier in T.TIERS:
            for p in doc["pairs"]:
                if p["status"] != "supported":
                    continue
                for a in ("base", "alt"):
                    job = f"proof|{p['pair_id']}|{a}|{tier:g}"
                    if job in have:
                        continue
                    if not run_job(job, ["proof", p["pair_id"], a, str(tier)], tier + 5.0, rows_path,
                                   wall_guard=tier * 1.5 + 60):
                        return
    elif mode == "physical":
        for p in doc["pairs"]:
            if p["status"] not in ("supported", "unsupported"):
                continue
            for a in ("base", "alt"):
                job = f"physical|{p['pair_id']}|{a}"
                if job in have:
                    continue
                if not run_job(job, ["physical", p["pair_id"], a], PHYS_RESERVE, rows_path, wall_guard=600):
                    return
    ru = resource.getrusage(resource.RUSAGE_SELF)
    T.jl_append(LEDGER, {"label": f"driver {mode} own process", "cpu_s": round(ru.ru_utime + ru.ru_stime, 4)})


if __name__ == "__main__":
    main()
