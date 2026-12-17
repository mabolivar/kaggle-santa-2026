#!/usr/bin/env python3
"""R0: build and time the frozen manifest for the pairwise-ranking research wave.

  python3 scripts/rank_manifest.py build  --out <manifest.json>     # splits + hashes (no solver runs)
  python3 scripts/rank_manifest.py states --manifest <m> --out <states.jsonl> [--ids ...]
        # anchor (K=128, nalt=1) run per pilot puzzle: decision count D, sampled indices, state hashes,
        # virtual/physical length, CPU.  Run timed: flock <lane lock> taskset -c <core> ...
  python3 scripts/rank_manifest.py smoke                             # deterministic tiny check
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.io import load_puzzles  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402

SALT = "rank-r0-20261217"
SOLVER = "27d340a7ca3a97de3642425cb11f308f7d9a6b56"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hkey(pid):
    return hashlib.sha256(f"{SALT}:{pid}".encode()).hexdigest()


def ids_of(path):
    with open(path) as fh:
        return [r["id"] for r in csv.DictReader(fh)]


def build(args):
    prac = load_puzzles(ROOT / "data/practice_puzzles.csv")
    rows = [(i, p) for i, p in enumerate(prac) if p.family != "tiny"]
    bits = sorted(max(p.targets).bit_length() for _, p in rows)
    med = bits[len(bits) // 2]
    def stratum(p):
        return f"{p.family}/{'lo' if max(p.targets).bit_length() < med else 'hi'}"
    train_pool = [p for i, p in rows if i % 4 != 0]
    val_pool = [p for i, p in rows if i % 4 == 0]
    fams = sorted({p.family for _, p in rows})
    train, val = [], []
    for f in fams:
        got = []
        for b in ("lo", "hi"):
            c = sorted((p for p in train_pool if stratum(p) == f"{f}/{b}"), key=lambda p: hkey(p.id))
            got += [p.id for p in c[:3]]
        fill = sorted((p for p in train_pool if p.family == f and p.id not in got), key=lambda p: hkey(p.id))
        got += [p.id for p in fill][: 6 - len(got)]       # short stratum (multiplicative/hi): fill within family
        train += got
        c = sorted((p for p in val_pool if p.family == f), key=lambda p: hkey(p.id))
        pick = []
        for b in ("lo", "hi"):
            x = next((p for p in c if stratum(p).endswith(b) and p.id not in pick), None)
            if x:
                pick.append(x.id)
        pick += [p.id for p in c if p.id not in pick][: 3 - len(pick)]
        val += pick
    assert len(train) == 24 and len(val) == 12 and not set(train) & set(val)

    scored = load_puzzles(ROOT / "data/puzzles.csv")
    sid = [p.id for p in scored]
    exposed = {}
    def expose(name, ids):
        exposed[name] = sorted(set(ids))
    expose("dev80", ids_of(ROOT / "subsets/dev80.csv"))
    expose("dev30", ids_of(ROOT / "subsets/dev30.csv"))
    expose("untouched160", ids_of(ROOT / "subsets/untouched160.csv"))
    expose("dagger_heldout_[17::33][:30]", sid[17::33][:30])
    expose("bisect_[::33][:30]", sid[::33][:30])
    expose("distance_oracle_[::5]", sid[::5])
    expose("pair_or_darp_[7::40]", sid[7::40])
    import re
    named = set()
    for d in ("report", "docs/plans"):
        for f in (ROOT / d).glob("*.md"):
            named |= set(re.findall(r"scored_\d{4}", f.read_text()))
    expose("named_in_reports_or_plans", named)
    ex = set().union(*exposed.values())
    remain = sorted((i for i in sid if i not in ex), key=hkey)
    final = sorted(remain[:100])

    m = {
        "name": "rank-r0", "schema_version": rm.SCHEMA_VERSION, "solver_sha": SOLVER,
        "plan": "docs/plans/2026-12-17-feat-pairwise-dagger-research-plan.md (plan commit 4fd1c3c)",
        "inputs": {"puzzles.csv": sha(ROOT / "data/puzzles.csv"),
                   "practice_puzzles.csv": sha(ROOT / "data/practice_puzzles.csv"),
                   "dagger_weights.json": sha(ROOT / "src/santa/dagger_weights.json")},
        "env": {"python": platform.python_version(), "machine": platform.machine(), "vcpu": os.cpu_count(),
                "threads": {"OMP_NUM_THREADS": 1, "NUMBA_NUM_THREADS": 1, "OPENBLAS_NUM_THREADS": 1},
                "seed": 0},
        "splits": {
            "rule": ("practice only for the pilot; non-tiny; train = row index % 4 != 0, validation = index % 4 == 0 "
                     "(the original DAgger split, original order). Strata = family x max-target bit length "
                     f"(lo < {med} <= hi). Train: 3 per stratum by sha256('{SALT}:'+id), a short stratum filled from the same family. Validation: 3 per "
                     "family (one lo, one hi, then next by hash)."),
            "bit_median": med,
            "pilot_train": train, "pilot_val": val,
            "train_pool": [p.id for p in train_pool], "val_pool": [p.id for p in val_pool],
            "exposure_note": ("practice validation split was used to tune pi4..pi7 (alpha line search, DAgger "
                              "round selection): it is NOT clean for pi7 claims; it is clean for new R-policies' "
                              "labels (no training labels on it)."),
            "scored_reserved": "all 1000 scored IDs are reserved for evaluation; none are used in this pilot",
            "final_scored": final,
            "final_status": ("exploratory: disjoint from all known development/test subsets listed in "
                             "'exposed', but every scored ID was historically exposed to incumbent (v18 lineage) "
                             "construction and earlier chat-era scratch subsets are not fully documented. "
                             "Running it is a separate owner decision."),
            "exposed": {k: len(v) for k, v in exposed.items()},
            "exposed_union": len(ex),
        },
        "states": {"trajectory": "anchor: run_loop(K=128, nalt=1) == split_beam.construct(K=128)",
                   "decision_round": "round whose chosen target price c > 1 (pulse_sbalt rounds_alt)",
                   "sample": "pilot_state_indices(D) = sorted{min(D-1, floor(q*D/8)) : q in 1,3,5,7}",
                   "recipe": {"puzzle": "<id>", "trajectory": "anchor", "K": 128, "decision": "<d>"},
                   "hash": "rank_manifest.state_hash(pool, rem)"},
        "controls": {
            "u7_exact": "pulse_sbalt.construct_alt(K=128, nalt=8, mode='exact', window=3, node cap 200k)",
            "u7_anchor": "construct_alt(K=128, nalt=1) == split_beam.construct(K=128)",
            "cond96": "pool 96 only after a non-exact 128 squeeze (split_beam.solve-style); keep shorter valid; "
                      "charge both. The replication control, applied to BOTH arms",
            "both": "always build 128 and 96, keep shorter valid, charge both (separate, more expensive control)",
            "pi7": "dagger.load_pol(name='pi7') via dagger.solve_vr; legacy reference, loaded explicitly",
            "lns": "value_lns, seeds 0 and 1, 10 s each, identical on both sides, run only under a bench lock",
        },
        "budgets": {"pilot_cpu_min_per_worker": 30, "label_caps": "node/CPU caps only (no wall limits)",
                    "bench": {"lanes": {"/home/user/wt2/bench2.lock": 2, "/home/user/wt2/bench3.lock": 3},
                              "dev_cores": "0-1"}},
        "gates": "plan section 'Decision rules and reporting' (frozen as written at 4fd1c3c)",
    }
    m["manifest_hash"] = rm.chash({k: v for k, v in m.items()})
    Path(args.out).write_text(json.dumps(m, indent=1) + "\n")
    print(m["manifest_hash"], len(train), len(val), len(final), len(ex))


def states(args):
    from santa.pulse_sbalt import program_of
    m = json.loads(Path(args.manifest).read_text())
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    ids = args.ids.split(",") if args.ids else m["splits"]["pilot_train"] + m["splits"]["pilot_val"]
    done = set()
    if Path(args.out).exists():
        done = {json.loads(l)["puzzle"] for l in open(args.out)}
    for pid in ids:
        if pid in done:
            continue
        p = prac[pid]
        seen = []
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append((d.index, rm.state_hash(d.pool, d.rem))))
        cpu_build = time.process_time() - t0
        prog, info = program_of(p, pool)
        cpu = time.process_time() - t0
        D = len(seen)
        idx = rm.pilot_state_indices(D)
        split = "train" if pid in m["splits"]["pilot_train"] else "val"
        rec = {"puzzle": pid, "split": split, "family": p.family, "D": D, "indices": idx,
               "states": [seen[i][1] for i in idx], "virtual": len(pool.defs),
               "physical": None if prog is None else len(prog), "exact_fit": info.get("exact_fit", info.get("exact")),
               "info": {k: v for k, v in info.items() if isinstance(v, (int, float, bool, str))},
               "cpu_build_s": round(cpu_build, 3), "cpu_s": round(cpu, 3), "manifest": m["manifest_hash"]}
        with open(args.out, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(pid, D, idx, rec["virtual"], rec["physical"], rec["cpu_s"], flush=True)


def smoke(_):
    prac = load_puzzles(ROOT / "data/practice_puzzles.csv")
    p = next(x for x in prac if x.family == "tiny")
    pool, _, _ = rm.run_loop(p, K=128, nalt=1)
    print(p.id, len(pool.defs), rm.chash(rm.state_recipe(pool, set())))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--out", required=True); b.set_defaults(f=build)
    s = sub.add_parser("states"); s.add_argument("--manifest", required=True); s.add_argument("--out", required=True)
    s.add_argument("--ids", default=""); s.set_defaults(f=states)
    k = sub.add_parser("smoke"); k.set_defaults(f=smoke)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
