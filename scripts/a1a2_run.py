"""Run the owner's A2 and A1 experiments (comment 7857388132 on PR #1) on the 12 gate 2 practice
parents.

Budget (user, 2026-12-19): 5 CPU-minutes per puzzle per experiment, split equally across that
experiment's arms: A2 has 4 arms at 75 s each, A1 has 2 arms at 150 s each. Checkpoints at 1 s,
30 s and the arm's cap. Every job runs in its own forked worker under a memory limit
(`fwd_pulse_gate.run_jobs`), with its peak memory recorded.

  python3 scripts/a1a2_run.py --out <dir> [--workers 3] [--ids a,b] [--exp A2,A1] [--dry-run]

--dry-run uses a 1 s cap per arm on the first parent only. Configuration is frozen in
`config.json` before any result is written.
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

BUDGET_PER_PUZZLE = 300.0
A2_ARMS = ("prod_beam", "beam", "dfs", "dfs_recipe")
A1_ARMS = ("numeric", "ranked")


def _peak_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def _checkpoints(events, cps):
    return {str(c): min([u for t, u in events if t <= c], default=None) for c in cps}


def job_a2(pid, arm, cap, puzzle):
    from santa.a2_search import run_arm
    from santa.verify import check_program
    t0 = time.process_time()
    prog, rec = run_arm(puzzle, arm, cap)
    v0 = time.process_time()
    replay = check_program(puzzle, prog) if prog else None
    verify_cpu = time.process_time() - v0
    rec.update(exp="A2", id=pid, cap_s=cap, replay_U=replay, replay_ok=(replay == rec["U"]),
               verify_cpu_s=round(verify_cpu, 3),
               checkpoints=_checkpoints(rec["events"], (1.0, 30.0, cap)),
               program=[list(i) for i in prog] if prog else None,
               total_cpu_s=round(time.process_time() - t0, 3), peak_mb=_peak_mb())
    rec["cap_violation"] = rec["total_cpu_s"] > cap * 1.05 + 2.0
    return rec


def job_a1(pid, arm, cap, puzzle):
    from santa import fwd_pulse_alloc as fa
    from santa.fwd_dfs import search_numeric, search_ranked
    from santa.verify import check_program
    t0 = time.process_time()
    fn = search_ranked if arm == "ranked" else search_numeric
    rec = fa.run(puzzle, cap, checkpoints=(1.0, 30.0, cap), search=fn)
    prog = [tuple(i) for i in rec["program"]] if rec["program"] else None
    replay = check_program(puzzle, prog) if prog else None
    rec.update(exp="A1", arm=arm, id=pid, replay_U=replay, replay_ok=(replay == rec["U"]),
               total_cpu_s=round(time.process_time() - t0, 3), peak_mb=_peak_mb())
    rec["cap_violation"] = rec["total_cpu_s"] > cap * 1.05 + 2.0
    return rec


def dispatch(job):
    kind = job[0]
    return job_a2(*job[1:]) if kind == "A2" else job_a1(*job[1:])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--ids")
    ap.add_argument("--exp", default="A2,A1")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mem-gb", type=float)
    ap.add_argument("--skip", type=Path, help="results.jsonl of an interrupted run: skip its completed jobs")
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
    exps = a.exp.split(",")
    caps = {"A2": 1.0 if a.dry_run else BUDGET_PER_PUZZLE / len(A2_ARMS),
            "A1": 1.0 if a.dry_run else BUDGET_PER_PUZZLE / len(A1_ARMS)}
    jobs = []
    for i in ids:
        if "A2" in exps:
            jobs += [("A2", i, arm, caps["A2"], P[i]) for arm in A2_ARMS]
        if "A1" in exps:
            jobs += [("A1", i, arm, caps["A1"], P[i]) for arm in A1_ARMS]
    if a.skip:
        done = {(r["exp"], r["id"], r["arm"]) for r in map(json.loads, open(a.skip))
                if not r.get("incomplete")}
        jobs = [j for j in jobs if (j[0], j[1], j[2]) not in done]
    a.out.mkdir(parents=True, exist_ok=True)
    cfg = dict(skip=str(a.skip) if a.skip else None, n_jobs=len(jobs), ids=ids, exps=exps, caps=caps, a2_arms=A2_ARMS, a1_arms=A1_ARMS,
               a2_constructor=dict(theta=4, cap=40, look=2, K=3, join=0, width=6, alpha=1.0),
               a1=dict(decide=False, dive=None, completion_share=0.2, forced=True,
                       dedupe="set seen once", bound="g + n >= U"),
               checkpoints=[1.0, 30.0, "cap"], dry_run=a.dry_run, workers=a.workers,
               manifest_sha256=gate.sha_file(gate.MANIFEST))
    (a.out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    gate._dispatch = dispatch                    # forked workers inherit this
    mem = int(a.mem_gb * 2**30) if a.mem_gb else gate.default_mem_bytes(a.workers)
    n = bad = incomplete = 0
    total = 0.0
    with open(a.out / "results.jsonl", "w") as fr:
        for rec in gate.run_jobs(jobs, a.workers, mem):
            fr.write(json.dumps(rec) + "\n")
            fr.flush()
            n += 1
            total += rec.get("total_cpu_s") or rec.get("cpu_s") or 0.0
            if rec.get("incomplete"):
                incomplete += 1
            elif not rec.get("replay_ok") or rec.get("cap_violation"):
                bad += 1
    summary = dict(n=n, failures=bad, incomplete=incomplete, total_cpu_s=round(total, 3),
                   mem_limit_bytes=mem, dry_run=a.dry_run)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if bad == 0 and incomplete == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
