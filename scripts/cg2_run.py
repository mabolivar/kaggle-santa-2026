"""CG-2 on practice_0030 (owner comment 7875831193). One stage per process, for isolation.

  python3 scripts/cg2_run.py freeze <out>     ledger + hashes + settings -> out/freeze.json
  python3 scripts/cg2_run.py A <out>          representation check (control + reference pieces)
  python3 scripts/cg2_run.py B <out>          independent, fixed priorities (control only)
  python3 scripts/cg2_run.py C <out>          independent, adaptive LP duals (control only)
Stage B and C never read the reference: they load only the control from the archive blob.
CPU caps (process CPU, setrlimit hard backstop): A 600 s, B 1,200 s, C 1,200 s.
"""
from __future__ import annotations

import hashlib
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PID = "practice_0030"
ARCHIVE = "docs/plans/fwd_pulse/confirm/run/results.jsonl"
ARCHIVE_COMMIT = "59b8e28"
ARCHIVE_BLOB = "2cd5d1677ea5afad57b81e997e6d09051280e68a"
CONTROL_SHA = "see freeze.json"
REF_FILE = "docs/plans/fwd_pulse/cg1/screen_run/results.jsonl"
CAPS = {"A": 600.0, "B": 1200.0, "C": 1200.0}


def _sha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def _puzzle():
    from santa.io import load_puzzles
    return {q.id: q for q in load_puzzles(ROOT / "data/practice_puzzles.csv")}[PID]


def load_control():
    blob = subprocess.run(["git", "-C", str(ROOT), "rev-parse", f"{ARCHIVE_COMMIT}:{ARCHIVE}"],
                          capture_output=True, text=True).stdout.strip()
    assert blob == ARCHIVE_BLOB, blob
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{ARCHIVE_COMMIT}:{ARCHIVE}"],
                          capture_output=True, text=True).stdout
    rows = [json.loads(l) for l in text.splitlines() if l.strip()]
    r = [x for x in rows if x["id"] == PID and x["arm"] == "ctrl"]
    assert len(r) == 1
    return [tuple(i) for i in r[0]["program"]]


def load_reference():          # stage A only
    rows = [json.loads(l) for l in open(ROOT / REF_FILE)]
    r = [x for x in rows if x["id"] == PID and x["arm"] == "lns"]
    assert len(r) == 1
    prog = [tuple(i) for i in r[0]["program"]]
    assert _sha(prog) == r[0]["output_sha"]
    return prog


def main():
    stage, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    from santa import cg2_owner as cg
    from santa.verify import check_program
    p = _puzzle()
    if stage == "freeze":
        if any(out.glob("stage_*.json")):
            raise SystemExit("ledger not empty")
        C = load_control()
        frz = dict(id=PID, control_sha=_sha(C), control_len=check_program(p, C),
                   archive=dict(path=ARCHIVE, commit=ARCHIVE_COMMIT, blob=ARCHIVE_BLOB),
                   reference=dict(path=REF_FILE, use="stage A only"),
                   seed=cg.SEED, batch=cg.BATCH, master_s=cg.MASTER_S, hub_helpers=cg.HUB_HELPERS,
                   hub_call_s=cg.HUB_CALL_S, stop_at=cg.STOP_AT, caps=CAPS,
                   tie_breaks="hubs: consumers desc then value asc (fixed); LP dual sum desc then value asc (adaptive)",
                   cpsat="1 worker, random_seed 1, hinted with the incumbent")
        (out / "freeze.json").write_text(json.dumps(frz, indent=1) + "\n")
        print(json.dumps(frz))
        return
    cap = CAPS[stage]
    resource.setrlimit(resource.RLIMIT_CPU, (int(cap) + 30, int(cap) + 60))
    frz = json.load(open(out / "freeze.json"))
    C = load_control()
    assert _sha(C) == frz["control_sha"] and check_program(p, C) == 113
    logf = open(out / f"stage_{stage}.jsonl", "w")

    def log(rec):
        rec["t_utc"] = time.strftime("%H:%M:%S", time.gmtime())
        logf.write(json.dumps(rec) + "\n")
        logf.flush()

    t0 = time.process_time()
    if stage == "A":
        R = load_reference()
        rc, pos = cg.recipes_of(p, C)
        rr, _ = cg.recipes_of(p, R)
        pool = rc | rr
        chosen, obj, status = cg.solve_master(p, pool, sorted(rc), min(300.0, cap - 30))
        rec = dict(stage="A", pool=len(pool), control_pieces=len(rc), reference_pieces=len(rr),
                   status=status, model=obj, cpu=round(time.process_time() - t0, 2))
        if chosen is not None:
            prog, L = cg.decode(p, chosen, pos)
            rec.update(physical=L, schedule_fail=prog is None,
                       from_reference=sum(1 for r in chosen if r in rr and r not in rc),
                       from_control=sum(1 for r in chosen if r in rc and r not in rr),
                       shared=sum(1 for r in chosen if r in rc and r in rr))
            if prog is not None:
                rec["sha"] = _sha(prog)
        log(rec)
        print(json.dumps(rec))
        return
    arm = "fixed" if stage == "B" else "adaptive"
    res = cg.run_arm(p, C, arm, cap - 20, log)
    prog = res.pop("program")
    if prog is not None:
        res["sha"] = _sha(prog)
        res["replay"] = check_program(p, prog)
        (out / f"stage_{stage}_best.json").write_text(json.dumps([list(i) for i in prog]))
    res["worker_cpu_s"] = round(sum(resource.getrusage(resource.RUSAGE_SELF)[:2]), 2)
    log(dict(summary=res))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
