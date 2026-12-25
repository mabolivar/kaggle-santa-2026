"""CG-1 matched practice screen (owner comments 7873188429 and 7874255718 on PR #1).

Parents: exactly 11 archived unchanged ctrl outputs (confirm/run/results.jsonl at 59b8e28, blob
2cd5d1677ea5afad57b81e997e6d09051280e68a), in the owner's order. Arms, once each per parent,
seed 1, from identical control bytes, 120 process CPU-s whole-worker cap (setup, solver, decode
and replay included, no tolerance):
  lns       unchanged value_lns continued from the control
  fixed     cg1_cover, uniform rewards + Pulse blocks + mask DP
  adaptive  cg1_cover, cover-LP duals + the same generator and DP
Gates before launch: input hashes, physical replay, empty ledger, reach >= 3% of parent writes.
Stops: budget breach, input mismatch, invalid or longer output, incomplete worker.

  python3 scripts/cg1_run.py --out <dir> [--workers 4] [--check-only]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fwd_pulse_gate as gate  # noqa: E402

IDS = ["practice_0027", "practice_0026", "practice_0010", "practice_0022", "practice_0032",
       "practice_0014", "practice_0030", "practice_0004", "practice_0011", "practice_0020",
       "practice_0007"]
ARCHIVE = "docs/plans/fwd_pulse/confirm/run/results.jsonl"
ARCHIVE_COMMIT = "59b8e28"
ARCHIVE_BLOB = "2cd5d1677ea5afad57b81e997e6d09051280e68a"
ARMS = ["lns", "fixed", "adaptive"]
CAP = 120.0
HEADROOM = 6.0
SEED = 1
REACH_MIN = 0.03


def _cpu():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def _ser(prog):
    return json.dumps([list(i) for i in prog], separators=(",", ":"))


def _sha(prog):
    return hashlib.sha256(_ser(prog).encode()).hexdigest()


def job(pid, arm, cap, puzzle, prog_in):
    from santa.verify import check_program
    c0 = _cpu()
    prog = [tuple(i) for i in prog_in]
    before = check_program(puzzle, prog)
    st = {}
    left = max(0.0, cap - HEADROOM - (_cpu() - c0))
    t0 = time.process_time()
    if arm == "lns":
        from santa import value_lns
        out = value_lns.improve(puzzle, [prog], time_limit=left, seed=SEED, stats=st)
    else:
        from santa import cg1_cover
        out = cg1_cover.improve(puzzle, prog, left, arm, st)
    solver_cpu = time.process_time() - t0
    after = check_program(puzzle, out)
    rec = dict(id=pid, arm=arm, seed=SEED, cap_s=cap, before=before, after=after,
               input_sha=_sha(prog), output_sha=_sha(out), solver_cpu_s=round(solver_cpu, 3),
               stats={k: v for k, v in st.items() if isinstance(v, (int, float))},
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
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args(argv)
    from santa import cg1_cover, value_lns
    from santa.verify import check_program

    blob = subprocess.run(["git", "-C", str(ROOT), "rev-parse", f"{ARCHIVE_COMMIT}:{ARCHIVE}"],
                          capture_output=True, text=True).stdout.strip()
    if blob != ARCHIVE_BLOB:
        raise SystemExit(f"archive blob mismatch {blob}")
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{ARCHIVE_COMMIT}:{ARCHIVE}"],
                          capture_output=True, text=True).stdout
    rows = [json.loads(l) for l in text.splitlines() if l.strip()]
    ctrl = {}
    for r in rows:
        if r["arm"] == "ctrl":
            if r["id"] in ctrl:
                raise SystemExit(f"duplicate control {r['id']}")
            ctrl[r["id"]] = r
    sealed = gate.sealed_ids()
    P = gate.load_practice(IDS)
    inputs, checks = {}, []
    for i in IDS:
        if i not in ctrl or i in sealed:
            raise SystemExit(f"missing or sealed {i}")
        prog = [tuple(x) for x in ctrl[i]["program"]]
        n = check_program(P[i], prog)
        if n != ctrl[i]["after"]:
            raise SystemExit(f"replay mismatch {i}")
        wins, _ = cg1_cover.tile(P[i], prog)
        inputs[i] = prog
        checks.append(dict(id=i, writes=n, sha256=_sha(prog), windows=len(wins),
                           reach_writes=sum(w.H for w in wins),
                           obligations=sum(w.n for w in wins)))
    tot = sum(c["writes"] for c in checks)
    reach = sum(c["reach_writes"] for c in checks) / tot
    a.out.mkdir(parents=True, exist_ok=True)
    if (a.out / "results.jsonl").exists() and (a.out / "results.jsonl").stat().st_size:
        raise SystemExit("ledger not empty: refusing to rerun")
    cfg = dict(ids=IDS, arms=ARMS, cap_s=CAP, headroom_s=HEADROOM, seed=SEED,
               archive=dict(path=ARCHIVE, commit=ARCHIVE_COMMIT, blob=ARCHIVE_BLOB),
               inputs=checks, total_writes=tot, reach=round(reach, 4), reach_min=REACH_MIN,
               cg1=dict(MIN_OBL=cg1_cover.MIN_OBL, MAX_OBL=cg1_cover.MAX_OBL,
                        MIN_LEN=cg1_cover.MIN_LEN, MAX_LEN=cg1_cover.MAX_LEN,
                        BUDGET=cg1_cover.BUDGET, K_HELPERS=cg1_cover.K_HELPERS,
                        CALL_S=cg1_cover.CALL_S, N_PROPOSALS=cg1_cover.N_PROPOSALS),
               budget="worker rusage CPU <= cap, no tolerance; numba compiled in parent",
               workers=a.workers)
    (a.out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    print(json.dumps(dict(total_writes=tot, reach=round(reach, 4))))
    if reach < REACH_MIN:
        raise SystemExit("reach gate failed")
    if a.check_only:
        return 0
    for i in IDS:
        value_lns.warmup(P[i], inputs[i])
    jobs = []
    for k, i in enumerate(IDS):
        order = ARMS[k % 3:] + ARMS[:k % 3]
        jobs += [("CG1", i, arm, CAP, P[i], inputs[i]) for arm in order]
    want = {i: _sha(inputs[i]) for i in IDS}
    gate._dispatch = dispatch
    stop, n = None, 0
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
                if rec["input_sha"] != want[rec["id"]]:
                    why.append("input mismatch")
                if rec["after"] > rec["before"]:
                    why.append("longer than input")
            if why:
                stop = dict(id=rec.get("id"), arm=rec.get("arm"), reasons=why)
                break
    summary = dict(n=n, planned=len(jobs), stopped=stop)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))
    return 0 if stop is None and n == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
