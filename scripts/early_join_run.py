"""Fixed early join against matched beam (owner comments 7859039950 and 7859234326 on PR #1;
user approval in chat 2026-12-19, see docs/plans/fwd_pulse/early_join/APPROVAL.md).

12 gate 2 practice parents x {beam, beam_join} x 30 process CPU-s, including setup, joins and
verification: 720 CPU-s. Checkpoints at 1, 2 and 30 s. Each job runs in its own forked worker
under a memory limit (`fwd_pulse_gate.run_jobs`).

  python3 scripts/early_join_run.py --out <dir> [--workers 2] [--ids a,b] [--dry-run]

--dry-run uses a 2 s cap on the first parent only.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fwd_pulse_gate as gate  # noqa: E402

CAP = 30.0
ARMS = ("beam", "beam_join")
CPS = (1.0, 2.0, 30.0)


def _peak_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def _checkpoints(events, cps):
    return {str(c): min([u for t, u in events if t <= c], default=None) for c in cps}


def job(pid, arm, cap, puzzle):
    from santa.early_join import run_arm
    from santa.verify import check_program
    t0 = time.process_time()
    prog, rec = run_arm(puzzle, arm, cap)
    v0 = time.process_time()
    replay = check_program(puzzle, prog) if prog else None
    verify_cpu = time.process_time() - v0
    rec.update(id=pid, cap_s=cap, replay_U=replay, replay_ok=(replay == rec["U"]),
               verify_cpu_s=round(verify_cpu, 3),
               checkpoints=_checkpoints(rec["events"], CPS if cap >= 30 else (1.0, 2.0, cap)),
               program=[list(i) for i in prog] if prog else None,
               total_cpu_s=round(time.process_time() - t0, 3), peak_mb=_peak_mb())
    rec["cap_violation"] = rec["total_cpu_s"] > cap * 1.05 + 1.0
    if "join" in rec:
        rec["join_cap_violation"] = rec["join"]["join_cpu_s"] > 3.0 + 0.1
    return rec


def dispatch(j):
    return job(*j[1:])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--ids")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mem-gb", type=float)
    a = ap.parse_args(argv)
    man = gate.load_manifest()
    gate.check_inputs(man, 2)
    allowed, sealed = set(man["allowed_ids"]), gate.sealed_ids()
    parents = man["gate2"]["parents"]
    ids = a.ids.split(",") if a.ids else (parents[:1] if a.dry_run else parents)
    for i in ids:
        gate.check_id(i, man, allowed, sealed)
        if i not in parents:
            raise SystemExit(f"{i} is not a gate 2 parent")
    P = gate.load_practice(ids)
    cap = 2.0 if a.dry_run else CAP
    jobs = [("EJ", i, arm, cap, P[i]) for i in ids for arm in ARMS]
    a.out.mkdir(parents=True, exist_ok=True)
    from santa import early_join as ej
    cfg = dict(n_jobs=len(jobs), ids=ids, arms=ARMS, cap_s=cap, checkpoints=list(CPS),
               constructor=dict(theta=4, cap=40, look=2, K=3, join=0, width=6),
               join=dict(max_D=ej.MAX_D, probe_cpu_s=ej.PROBE_CPU, allowance_cpu_s=ej.ALLOWANCE_CPU,
                         keep=ej.KEEP, max_helpers=ej.MAX_HELPERS),
               dry_run=a.dry_run, workers=a.workers, manifest_sha256=gate.sha_file(gate.MANIFEST))
    (a.out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    gate._dispatch = dispatch
    mem = int(a.mem_gb * 2**30) if a.mem_gb else gate.default_mem_bytes(a.workers)
    n = bad = incomplete = 0
    total = 0.0
    with open(a.out / "results.jsonl", "w") as fr:
        for rec in gate.run_jobs(jobs, a.workers, mem):
            fr.write(json.dumps(rec) + "\n")
            fr.flush()
            n += 1
            total += rec.get("total_cpu_s") or 0.0
            if rec.get("incomplete"):
                incomplete += 1
            elif not rec.get("replay_ok") or rec.get("cap_violation") or rec.get("join_cap_violation"):
                bad += 1
    summary = dict(n=n, failures=bad, incomplete=incomplete, total_cpu_s=round(total, 3),
                   mem_limit_bytes=mem, dry_run=a.dry_run)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if bad == 0 and incomplete == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
