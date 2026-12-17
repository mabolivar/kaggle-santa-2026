"""Matched-compute benchmark driver for the Pulse experiments (plan U5a/U5b).

    PYTHONPATH=src python scripts/bench_pulse.py --set subsets/dev30.csv --base submissions/v18.csv \
        --arms baseline lns pulse --seconds 2 --workers 1 --seed 1 --out-dir submissions/pulse-screen

Preflight: subset ids unique with positive weights, every id in the puzzles file, every baseline
program verified. Each arm starts every puzzle from the baseline program (fresh state) with the
same per-puzzle wall budget; a candidate is accepted only after check_program and only if not
longer than the baseline. Outputs per arm: OUT/ARM.csv (baseline for every puzzle not in the set,
so scripts/eval_dev.py can score it) and one JSONL row per (arm, puzzle) in OUT/runs.jsonl.
Optional arms are imported lazily: a missing module only skips that arm.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import traceback
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.verify import check_program  # noqa: E402


# --------------------------------------------------------------------------- arms
def arm_baseline(puzzle, prog, seconds, seed, st):
    return prog


def arm_lns(puzzle, prog, seconds, seed, st):
    from santa import value_lns
    return value_lns.improve(puzzle, [prog], time_limit=seconds, seed=seed, stats=st)


def arm_pulse(puzzle, prog, seconds, seed, st):
    from santa import pulse_repair
    return pulse_repair.improve(puzzle, prog, time_limit=seconds, seed=seed, stats=st)


def arm_pulse_hybrid(puzzle, prog, seconds, seed, st):
    """Half LNS, then window repair on the best verified trace (plan U3 integration)."""
    from santa import pulse_repair, value_lns
    t0 = time.monotonic()
    s1 = {}
    p = value_lns.improve(puzzle, [prog], time_limit=seconds / 2, seed=seed, stats=s1)
    left = seconds - (time.monotonic() - t0)
    s2 = {}
    if left > 0.05:
        p = pulse_repair.improve(puzzle, p, time_limit=left, seed=seed, stats=s2)
    st["lns"] = {k: v for k, v in s1.items() if isinstance(v, (int, float))}
    st["pulse"] = {k: v for k, v in s2.items() if k != "by_k"}
    return p


def arm_dag(puzzle, prog, seconds, seed, st):
    from santa import pulse_dag
    return pulse_dag.improve(puzzle, prog, time_limit=seconds, seed=seed, stats=st)


def arm_dag_hybrid(puzzle, prog, seconds, seed, st):
    from santa import pulse_dag, value_lns
    t0 = time.monotonic()
    s1 = {}
    p = value_lns.improve(puzzle, [prog], time_limit=seconds / 2, seed=seed, stats=s1)
    left = seconds - (time.monotonic() - t0)
    s2 = {}
    if left > 0.05:
        p = pulse_dag.improve(puzzle, p, time_limit=left, seed=seed, stats=s2)
    st["dag"] = s2
    return p


ARMS = {"baseline": arm_baseline, "lns": arm_lns, "pulse": arm_pulse,
        "pulse_hybrid": arm_pulse_hybrid, "dag": arm_dag, "dag_hybrid": arm_dag_hybrid}
NEEDS = {"lns": ["santa.value_lns"], "pulse": ["santa.pulse_repair"],
         "pulse_hybrid": ["santa.pulse_repair", "santa.value_lns"], "dag": ["santa.pulse_dag"],
         "dag_hybrid": ["santa.pulse_dag", "santa.value_lns"]}


def available(arm):
    import importlib
    for m in NEEDS.get(arm, []):
        try:
            importlib.import_module(m)
        except Exception as e:  # noqa: BLE001
            return f"{m}: {e!r}"
    return None


# --------------------------------------------------------------------------- worker
def _peak_bytes():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def _job(args):
    arm, puzzle, prog, seconds, seed = args
    st = {}
    c0, w0 = time.process_time(), time.monotonic()
    out, err = None, None
    try:
        out = ARMS[arm](puzzle, prog, seconds, seed, st)
        out = [tuple(i) for i in out]
        check_program(puzzle, out)
    except Exception as e:  # noqa: BLE001
        err = repr(e) + " " + traceback.format_exc(limit=2).replace("\n", " | ")
        out = None
    cpu, wall = time.process_time() - c0, time.monotonic() - w0
    return arm, puzzle.id, out, err, cpu, wall, _peak_bytes(), st


def _init(warm):
    if warm:
        from santa import value_lns
        value_lns.warmup(*warm)


def _jsonable(x):
    try:
        json.dumps(x)
        return x
    except TypeError:
        if isinstance(x, dict):
            return {str(k): _jsonable(v) for k, v in x.items()}
        if isinstance(x, (list, tuple, set)):
            return [_jsonable(v) for v in x]
        return repr(x)


# --------------------------------------------------------------------------- main
def preflight(set_path, puzzles_path, base_path):
    rows = list(csv.DictReader(open(set_path)))
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"duplicate ids in {set_path}")
    W = {r["id"]: float(r.get("weight") or 1.0) for r in rows}
    if any(w <= 0 for w in W.values()):
        raise SystemExit("non-positive weight")
    if not Path(puzzles_path).exists() or not Path(base_path).exists():
        raise SystemExit(f"missing {puzzles_path if not Path(puzzles_path).exists() else base_path}"
                         " - scored comparisons skipped")
    P = {p.id: p for p in load_puzzles(puzzles_path)}
    missing = [i for i in ids if i not in P]
    if missing:
        raise SystemExit(f"ids not in puzzles: {missing[:5]}")
    base = load_submission(base_path)
    for i in ids:
        if i not in base:
            raise SystemExit(f"baseline lacks {i}")
        check_program(P[i], base[i])
    return ids, W, P, base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=str(ROOT / "subsets/dev30.csv"))
    ap.add_argument("--base", default=str(ROOT / "submissions/v18.csv"))
    ap.add_argument("--puzzles", default=str(ROOT / "data/puzzles.csv"))
    ap.add_argument("--arms", nargs="+", default=["baseline", "lns"])
    ap.add_argument("--seconds", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out-dir", default=str(ROOT / "submissions/pulse-screen"))
    ap.add_argument("--ids", nargs="*", default=None)
    a = ap.parse_args()

    ids, W, P, base = preflight(a.set, a.puzzles, a.base)
    if a.ids:
        ids = [i for i in ids if i in set(a.ids)]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True).stdout.strip()
    except Exception:  # noqa: BLE001
        sha = None
    cfg = dict(set=Path(a.set).name, base=Path(a.base).name, seconds=a.seconds, workers=a.workers,
               seed=a.seed)
    digest = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:10]
    run_id = f"{time.strftime('%Y%m%dT%H%M%S')}-{digest}"
    arms = []
    for arm in a.arms:
        if arm not in ARMS:
            raise SystemExit(f"unknown arm {arm}")
        why = available(arm)
        if why:
            print(f"skip arm {arm}: {why}")
        else:
            arms.append(arm)

    # warm-up on a fixed fixture (first set id), recorded as cold-start cost
    w0 = time.monotonic()
    warm = (P[ids[0]], base[ids[0]])
    _init(warm)
    cold = time.monotonic() - w0
    print(f"run {run_id} sha {sha} arms {arms} puzzles {len(ids)} cold-start {cold:.1f}s", flush=True)

    jobs = [(arm, P[i], base[i], a.seconds, a.seed) for arm in arms for i in ids]
    res = {arm: {} for arm in arms}
    jl = open(out / "runs.jsonl", "a")
    with Pool(a.workers, initializer=_init, initargs=(warm,)) as pool:
        for arm, pid, prog, err, cpu, wall, peak, st in pool.imap_unordered(_job, jobs):
            b = len(base[pid])
            fallback = None
            if prog is None:
                fallback = "error"
                kept = base[pid]
            elif len(prog) > b:
                fallback = "longer"
                kept = base[pid]
            else:
                kept = prog
            res[arm][pid] = kept
            row = dict(run_id=run_id, git_sha=sha, config_digest=digest, puzzle_fingerprint=hashlib.sha1(
                repr((P[pid].starting_values, P[pid].targets, P[pid].value_limit)).encode()).hexdigest()[:10],
                id=pid, seed=a.seed, subset=Path(a.set).stem, arm=arm, scope="physical_program",
                budget_unit="wall_seconds", budget=a.seconds,
                status="ok" if prog is not None else "error", reason=err,
                raw_length=len(prog) if prog is not None else None, retained_length=len(kept),
                baseline_length=b, fallback_reason=fallback, cpu_seconds=round(cpu, 3),
                wall_seconds=round(wall, 3), peak_bytes=peak, weight=W[pid], stats=_jsonable(st))
            jl.write(json.dumps(row) + "\n")
            jl.flush()
    jl.close()

    print(f"{'arm':14s} {'raw':>7s} {'weighted':>12s} {'saved_w':>9s} {'W/T/L':>9s}")
    bw = sum(W[i] * len(base[i]) for i in ids)
    for arm in arms:
        full = dict(base)
        full.update(res[arm])
        write_submission(out / f"{arm}.csv", {k: v for k, v in full.items() if k in P})
        raw = sum(len(res[arm][i]) for i in ids)
        wt = sum(W[i] * len(res[arm][i]) for i in ids)
        wins = sum(len(res[arm][i]) < len(base[i]) for i in ids)
        loss = sum(len(res[arm][i]) > len(base[i]) for i in ids)
        print(f"{arm:14s} {raw:7d} {wt:12,.0f} {bw - wt:9,.0f} {wins:3d}/{len(ids) - wins - loss}/{loss}")


if __name__ == "__main__":
    main()
