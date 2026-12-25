"""Practice LNS screen (owner comment 7859605948 on PR #1).

Inputs: the frozen, replayed 30 s programs of the three-arm wave
(docs/plans/fwd_pulse/three_arm/run/results.jsonl). Arms, 270 process CPU-s each including setup
and verification, LNS seed 1 in every arm:
  ctrl  A program + unchanged value_lns
  C     C program + unchanged value_lns   (C won the A/B/C selection rule)
  modA  A program + value_lns_sq          (square / target-sum repair)
Numba kernels are compiled (or loaded from cache) in the parent before forking, outside every
arm's budget. Each worker's whole rusage CPU must be <= 270 s, no tolerance; the LNS deadline
leaves HEADROOM s for setup, final replay and reporting. The wave stops on a budget breach, an
invalid replay, an input mismatch or a result longer than its input.

  python3 scripts/lns_screen.py --out <dir> [--workers 4] [--dry-run]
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

CAP = 270.0
HEADROOM = 6.0
SEED = 1
ARMS = {"ctrl": ("A", "value_lns"), "C": ("C", "value_lns"), "modA": ("A", "value_lns_sq")}
EXTRA_ARMS = {"modC": ("C", "value_lns_sq")}      # owner comment 7867903563: run alone with --arms modC
INPUTS = ROOT / "docs/plans/fwd_pulse/three_arm/run/results.jsonl"


def _cpu():
    ru = resource.getrusage(resource.RUSAGE_SELF)
    return ru.ru_utime + ru.ru_stime


def _sha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog]).encode()).hexdigest()[:16]


def job(pid, arm, cap, puzzle, prog_in):
    import importlib
    from santa.verify import check_program
    c0 = _cpu()
    mod = importlib.import_module("santa." + ARMS[arm][1])
    prog_in = [tuple(i) for i in prog_in]
    before = check_program(puzzle, prog_in)
    st = {}
    left = cap - HEADROOM - (_cpu() - c0)
    t0 = time.process_time()
    out = mod.improve(puzzle, [prog_in], time_limit=max(0.0, left), seed=SEED, stats=st)
    lns_cpu = time.process_time() - t0
    after = check_program(puzzle, out)
    rec = dict(id=pid, arm=arm, source=ARMS[arm][0], lns=ARMS[arm][1], seed=SEED, cap_s=cap,
               before=before, after=after, input_sha=_sha(prog_in), lns_cpu_s=round(lns_cpu, 3),
               stats={k: v for k, v in st.items() if not isinstance(v, str)},
               program=[list(i) for i in out],
               peak_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    rec["worker_cpu_s"] = round(_cpu(), 3)
    rec["budget_breach"] = rec["worker_cpu_s"] > cap
    return rec


def dispatch(j):
    return job(*j[1:])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--arms", help="comma list; default ctrl,C,modA")
    a = ap.parse_args(argv)
    if a.arms:
        ARMS.update(EXTRA_ARMS)
    rows = [json.loads(line) for line in open(INPUTS)]
    progs = {(r["id"], r["arm"]): r["program"] for r in rows}
    man = gate.load_manifest()
    allowed, sealed = set(man["allowed_ids"]), gate.sealed_ids()
    ids = sorted({r["id"] for r in rows})
    for i in ids:
        gate.check_id(i, man, allowed, sealed)
    if a.dry_run:
        ids = ids[:1]
    P = gate.load_practice(ids)
    cap = 8.0 + HEADROOM if a.dry_run else CAP
    from santa import value_lns, value_lns_sq
    for i in ids:                                    # compile / load kernels before forking
        for m in (value_lns, value_lns_sq):
            m.warmup(P[i], [tuple(x) for x in progs[(i, "A")]])
    names = a.arms.split(",") if a.arms else ["ctrl", "C", "modA"]
    jobs = []
    for k, i in enumerate(ids):
        order = names[k % 3:] + names[:k % 3]
        jobs += [("LNS", i, arm, cap, P[i], progs[(i, ARMS[arm][0])]) for arm in order]
    want = {(i, arm): _sha([tuple(x) for x in progs[(i, ARMS[arm][0])]]) for i in ids for arm in names}
    a.out.mkdir(parents=True, exist_ok=True)
    cfg = dict(n_jobs=len(jobs), ids=ids, arms={k: ARMS[k] for k in names}, cap_s=cap, headroom_s=HEADROOM, seed=SEED,
               inputs=str(INPUTS.relative_to(ROOT)), order=[j[1:3] for j in jobs],
               budget="worker rusage CPU <= cap, no tolerance; numba compile in parent before fork",
               lns_params="value_lns.DEFAULTS unchanged in every arm", workers=a.workers,
               dry_run=a.dry_run)
    (a.out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    gate._dispatch = dispatch
    stop = None
    n = 0
    with open(a.out / "results.jsonl", "w") as fr:
        for rec in gate.run_jobs(jobs, a.workers, gate.default_mem_bytes(a.workers)):
            fr.write(json.dumps(rec) + "\n")
            fr.flush()
            n += 1
            why = []
            if rec.get("incomplete"):
                why.append("incomplete: " + str(rec["incomplete"]))
            else:
                if rec["budget_breach"]:
                    why.append(f"budget breach {rec['worker_cpu_s']}")
                if rec["input_sha"] != want[(rec["id"], rec["arm"])]:
                    why.append("input mismatch")
                if rec["after"] > rec["before"]:
                    why.append("longer than input")
            if why:
                stop = dict(id=rec.get("id"), arm=rec.get("arm"), reasons=why)
                break
    summary = dict(n=n, planned=len(jobs), stopped=stop, dry_run=a.dry_run)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if stop is None and n == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
