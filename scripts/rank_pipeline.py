"""C pilot driver (resumable JSONL). One ID at a time:
  run --id scored_0751 [--out submissions/rank_pipeline/rows.jsonl]
      build both arms (128, conditional 96), then per seed (0, 1): identical 10 s LNS on both arms, then the matched
      total-CPU LNS for the cheaper-construction arm. Wall-limited: run only under a bench lane lock.
  ledger   sum of recorded CPU
  report   tables (verifies every stored program with check_program)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import rank_pipeline as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_baseline import psha, replay_ok  # noqa: E402
from santa.value_lns import warmup  # noqa: E402

OUT = "submissions/rank_pipeline/rows.jsonl"
MANIFEST = "docs/plans/pilot_manifest.json"
ORDER = ["scored_0751", "scored_0938", "scored_0357", "scored_0021", "scored_0968", "scored_0864", "scored_0494",
         "scored_0996", "scored_0447", "scored_0275", "scored_0759", "scored_0492", "scored_0516", "scored_0947"]
ARMS = ["anchor", "exact"]
SEEDS = [0, 1]
MHASH = "a7aa78d8eb7b4b19"
SOLVER = "2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e"


def load(out):
    p = Path(out)
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def cmd_run(a):
    man = json.load(open(MANIFEST))
    assert a.id in man["splits"]["dev30_diagnostic"] and a.id not in man["splits"]["reserved_untouched"], a.id
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    p = P[a.id]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    rows = load(a.out)
    if any(r["id"] == a.id and r["stage"] == "done" for r in rows):
        print("already done", a.id); return
    cw0 = time.process_time()
    f = open(a.out, "a")

    def emit(r):
        f.write(json.dumps(dict(r, id=a.id, split="dev30_diagnostic", manifest_hash=MHASH, solver_sha=SOLVER), default=str) + "\n"); f.flush()
    built = {}
    for arm in ARMS:                                   # interleaved by arm, deterministic construction
        b = rp.build_arm(p, arm)
        built[arm] = b
        for K, r in (("128", b["r128"]), ("96", b["r96"])):
            if r is None:
                continue
            emit(dict(stage=f"build{K}", arm=arm, ok=r.get("ok"), virtual=r.get("virtual"), physical=r.get("physical"),
                      exact_fit=r.get("exact_fit"), sha=r.get("sha"), cpu=r["cpu"], cpu_build=r.get("cpu_build"),
                      cpu_squeeze=r.get("cpu_squeeze"), wall=r["wall"], err=r.get("err"),
                      prog=r.get("prog")))
        s = b["sel"]
        emit(dict(stage="select", arm=arm, triggered=s["triggered"], chosen=s["chosen"], outcome=s["retry_outcome"],
                  physical=s.get("physical"), sha=s["sha"], cpu_construct=b["cpu_construct"],
                  wall_construct=b["wall_construct"], prog=s["prog"], fallback=s["prog"] is None))
    if any(built[x]["sel"]["prog"] is None for x in ARMS):
        emit(dict(stage="done", cpu_process=time.process_time(), failure="no valid program for an arm; LNS skipped")); return
    warmup(p, [tuple(i) for i in built["anchor"]["sel"]["prog"]])
    cons = {x: built[x]["cpu_construct"] for x in ARMS}
    cheap = min(ARMS, key=lambda x: cons[x])
    for seed in SEEDS:
        for arm in (ARMS if seed % 2 == 0 else ARMS[::-1]):          # alternate order across seeds
            s = built[arm]["sel"]
            r = rp.run_lns(p, s["prog"], s["sha"], a.lns_secs, seed)
            emit(dict(stage="lns10", arm=arm, seed=seed, cpu_construct=cons[arm], **r))
        other = [x for x in ARMS if x != cheap][0]
        secs = rp.matched_secs(cons[cheap], cons[other], base=a.lns_secs)
        if secs > a.lns_secs + 1e-9:
            s = built[cheap]["sel"]
            r = rp.run_lns(p, s["prog"], s["sha"], secs, seed)
            emit(dict(stage="lnsmatch", arm=cheap, seed=seed, secs=secs, cpu_construct=cons[cheap], **r))
    bad = [r for r in load(a.out) if r["id"] == a.id and r["stage"].startswith("lns") and not (r["hash_ok"] and r["verified"])]
    emit(dict(stage="done", cpu_process=time.process_time(), cpu_driver=time.process_time() - cw0, hash_or_verify_failures=len(bad)))
    f.close()


def cmd_ledger(a):
    tot = 0.0
    for r in load(a.out):
        if r["stage"] == "done":
            tot += r.get("cpu_process", 0.0)       # whole process: imports, numba load, warmup, builds, LNS
    print(f"{tot:.1f}")


def main():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--id", required=True); r.add_argument("--out", default=OUT)
    r.add_argument("--lns-secs", type=float, default=rp.LNS_SECS)
    l = sp.add_parser("ledger"); l.add_argument("--out", default=OUT)
    a = ap.parse_args()
    {"run": cmd_run, "ledger": cmd_ledger}[a.cmd](a)


if __name__ == "__main__":
    main()
