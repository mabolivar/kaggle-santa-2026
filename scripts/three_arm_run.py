"""Three-arm practice comparison (owner comment 7859550127 on PR #1): A matched beam, B with
the square and target-sum recipes, C = B + fixed early join. 12 gate 2 practice parents x 3 arms
x 30 process CPU-s = 1,080 CPU-s, at most 4 workers, arm order rotated per parent.

Budget. Each job's whole forked worker (setup, calibration, search, cleanup, final replay) must
stay within CAP = 30 process CPU-s, measured by the worker's own rusage before it reports. The
search stops at CAP - HEADROOM on the constructor clock. A breach (> CAP, no tolerance), an
invalid replay, an input mismatch or a B/C seed mismatch stops the wave: no new jobs start.

  python3 scripts/three_arm_run.py --out <dir> [--workers 4] [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fwd_pulse_gate as gate  # noqa: E402

CAP = 30.0
HEADROOM = 1.0
ARMS = ("A", "B", "C")
CPS = (1.0, 2.0, 5.0, 15.0, 30.0)


def _input_sha(p):
    return hashlib.sha256(repr((p.id, tuple(p.starting_values), tuple(p.targets), p.value_limit,
                                p.registers)).encode()).hexdigest()[:16]


def _self_cpu():
    ru = resource.getrusage(resource.RUSAGE_SELF)
    return ru.ru_utime + ru.ru_stime


def job(pid, arm, cap, puzzle):
    from santa.recipes_b import run_arm3
    from santa.verify import check_program
    j0 = time.process_time()
    prog, rec = run_arm3(puzzle, arm, cap - HEADROOM)
    off = rec.pop("clock_start") - j0                 # constructor clock -> job clock
    events = [(round(t + off, 4), u) for t, u in rec["events"]]
    replay = check_program(puzzle, prog) if prog else None
    seed_replay = check_program(puzzle, [tuple(i) for i in rec["seed_program"]]) \
        if rec["seed_program"] else None
    rec.update(id=pid, cap_s=cap, input_sha=_input_sha(puzzle), events=events,
               replay_U=replay, replay_ok=(replay == rec["U"]),
               seed_replay_U=seed_replay, seed_replay_ok=(seed_replay == rec["seed_U"]),
               checkpoints={str(c): min([u for t, u in events if t <= c], default=None)
                            for c in CPS if c <= cap},
               program=[list(i) for i in prog] if prog else None,
               job_cpu_s=round(time.process_time() - j0, 4),
               peak_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    if "join" in rec:
        rec["join_cap_violation"] = rec["join"]["join_cpu_s"] > 3.0
    rec["worker_cpu_s"] = round(_self_cpu(), 4)      # whole forked worker, measured last
    rec["budget_breach"] = rec["worker_cpu_s"] > cap
    return rec


def dispatch(j):
    return job(*j[1:])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    man = gate.load_manifest()
    gate.check_inputs(man, 2)
    allowed, sealed = set(man["allowed_ids"]), gate.sealed_ids()
    parents = man["gate2"]["parents"]
    ids = parents[:1] if a.dry_run else parents
    for i in ids:
        gate.check_id(i, man, allowed, sealed)
    P = gate.load_practice(ids)
    cap = 3.0 if a.dry_run else CAP
    jobs = []
    for k, i in enumerate(ids):
        order = ARMS[k % 3:] + ARMS[:k % 3]           # rotate arm order per parent
        jobs += [("3A", i, arm, cap, P[i]) for arm in order]
    sha = {i: _input_sha(P[i]) for i in ids}
    a.out.mkdir(parents=True, exist_ok=True)
    from santa import early_join as ej
    cfg = dict(n_jobs=len(jobs), ids=ids, arms=ARMS, order=[j[1:3] for j in jobs], cap_s=cap,
               headroom_s=HEADROOM, search_stop_s=cap - HEADROOM, checkpoints=list(CPS),
               budget="worker rusage CPU <= cap, no tolerance; stop the wave on breach",
               constructor=dict(theta=4, cap=40, look=2, K=3, join=0, width=6, randomness=None),
               join=dict(max_D=ej.MAX_D, probe_cpu_s=ej.PROBE_CPU, allowance_cpu_s=ej.ALLOWANCE_CPU,
                         keep=ej.KEEP, max_helpers=ej.MAX_HELPERS),
               input_sha=sha, workers=a.workers, dry_run=a.dry_run,
               manifest_sha256=gate.sha_file(gate.MANIFEST))
    (a.out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    gate._dispatch = dispatch
    mem = gate.default_mem_bytes(a.workers)
    seeds = {}
    stop = None
    n = 0
    with open(a.out / "results.jsonl", "w") as fr:
        for rec in gate.run_jobs(jobs, a.workers, mem):
            fr.write(json.dumps(rec) + "\n")
            fr.flush()
            n += 1
            why = []
            if rec.get("incomplete"):
                why.append("incomplete: " + str(rec["incomplete"]))
            else:
                if rec["budget_breach"]:
                    why.append(f"budget breach {rec['worker_cpu_s']}")
                if rec.get("join_cap_violation"):
                    why.append("join allowance breach")
                if not rec["replay_ok"] or not rec["seed_replay_ok"]:
                    why.append("invalid replay")
                if rec["input_sha"] != sha[rec["id"]]:
                    why.append("input mismatch")
                if rec["arm"] in ("B", "C"):
                    s = seeds.setdefault(rec["id"], rec["seed_program"])
                    if s != rec["seed_program"]:
                        why.append("B/C seed mismatch")
            if why:
                stop = dict(id=rec.get("id"), arm=rec.get("arm"), reasons=why)
                break                                  # no new jobs start
    summary = dict(n=n, planned=len(jobs), stopped=stop, dry_run=a.dry_run)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if stop is None and n == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
