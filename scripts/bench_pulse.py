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


def _stage(st, name, fn, prog, *a, **kw):
    """Run one stage, record its input/output length, CPU and any internal error. Internal
    errors that the improver swallowed (stats errors/last_error) are surfaced as well."""
    s1 = {}
    c0 = time.process_time()
    rec = {"in": len(prog)}
    try:
        out = [tuple(i) for i in fn(*a, stats=s1, **kw)]
    except Exception as e:  # noqa: BLE001
        out = prog
        rec["error"] = repr(e)
    if s1.get("errors") or s1.get("last_error"):
        rec["error"] = rec.get("error") or str(s1.get("last_error"))
    rec.update(out=len(out), cpu=round(time.process_time() - c0, 3),
               stats={k: v for k, v in s1.items() if isinstance(v, (int, float))})
    st.setdefault("stages", {})[name] = rec
    return out


def arm_lns(puzzle, prog, seconds, seed, st):
    from santa import value_lns
    return _stage(st, "lns", value_lns.improve, prog, puzzle, [prog], time_limit=seconds, seed=seed)


def arm_pulse(puzzle, prog, seconds, seed, st):
    from santa import pulse_repair
    return _stage(st, "pulse", pulse_repair.improve, prog, puzzle, prog, time_limit=seconds, seed=seed)


def arm_pulse_hybrid(puzzle, prog, seconds, seed, st):
    """Half LNS, then window repair on the best verified trace (plan U3 integration)."""
    from santa import pulse_repair, value_lns
    t0 = time.monotonic()
    p = _stage(st, "lns", value_lns.improve, prog, puzzle, [prog], time_limit=seconds / 2, seed=seed)
    left = seconds - (time.monotonic() - t0)
    if left > 0.05:
        p = _stage(st, "pulse", pulse_repair.improve, p, puzzle, p, time_limit=left, seed=seed)
    return p


def arm_dag(puzzle, prog, seconds, seed, st):
    from santa import pulse_dag
    return _stage(st, "dag", pulse_dag.improve, prog, puzzle, prog, time_limit=seconds, seed=seed)


def arm_dag_hybrid(puzzle, prog, seconds, seed, st):
    from santa import pulse_dag, value_lns
    t0 = time.monotonic()
    p = _stage(st, "lns", value_lns.improve, prog, puzzle, [prog], time_limit=seconds / 2, seed=seed)
    left = seconds - (time.monotonic() - t0)
    if left > 0.05:
        p = _stage(st, "dag", pulse_dag.improve, p, puzzle, p, time_limit=left, seed=seed)
    return p


def arm_bd_search(puzzle, prog, seconds, seed, st):
    """Control: existing backward-demand search (13 configs) under the same time limit."""
    from santa import bd_mitm
    return bd_mitm.solve(puzzle, configs=bd_mitm.SEARCH_CONFIGS, time_limit=seconds)


def arm_bd_beam_bits(puzzle, prog, seconds, seed, st):
    """Control: bd_search + bits beams (registered policy; no internal time limit)."""
    from santa import bd_dist
    return bd_dist.solve(puzzle, beams=bd_dist.BITS_BEAMS)


def _tf(mode, **kw):
    def arm(puzzle, prog, seconds, seed, st):
        from collections import Counter
        from santa.target_pulse import tf_construct
        c = Counter()
        out = tf_construct(puzzle, mode=mode, seconds=seconds, seed=seed, stats=c, **kw)
        st.update({k: v for k, v in c.items()})
        if out is None:
            raise RuntimeError("no target-first program")
        return out
    return arm


def _bd2(arm, **kw):
    def run(puzzle, prog, seconds, seed, st):
        from collections import Counter
        from santa.bidir_pulse import bidir_construct
        c = Counter()
        out = bidir_construct(puzzle, arm=arm, seconds=seconds, seed=seed, stats=c, **kw)
        st.update({k: v for k, v in c.items()})
        if out is None:
            raise RuntimeError("no bidirectional program")
        return out
    return run


BD2_ARMS = {"bd2_start": _bd2("start"), "bd2_meet": _bd2("meet"),
            "bd2_bridge": _bd2("bridge", bridge=2)}


TF_ARMS = {
    "tf_greedy": _tf("greedy"), "tf_beam": _tf("beam"), "tf_dfs": _tf("dfs"),
    "tf_queue2": _tf("queue", pause=2), "tf_queue4": _tf("queue", pause=4),
    "tf_promise": _tf("promise"), "tf_queue2_noearly": _tf("queue", pause=2, early=False),
    "tf_queue2_t12": _tf("queue", pause=2, theta=12),
    "tf_queue2_t12_join": _tf("queue", pause=2, theta=12, join=2),
    "tf_beam_t8": _tf("beam", theta=8),
    # join=j is an extra-helper budget (prefix <= |R| + j writes); join_total=r a total-write
    # budget (U2 with r - |R| paid helpers, skipped when negative). Both are start-pool joins.
    "tf_beam_t8_join2": _tf("beam", theta=8, join=2),
    "tf_beam_t8_join4": _tf("beam", theta=8, join=4),
    "tf_beam_t8_total4": _tf("beam", theta=8, join_total=4),
    "tf_beam_t8_total6": _tf("beam", theta=8, join_total=6),
}
# Queue confounders: pause depth counts macro reductions (one may emit two writes).
# _order: g + h only orders the heap (no incumbent cuts); _reopen: best-g reopening of D.
for _name, _mode, _pause in (("tf_queue2", "queue", 2), ("tf_queue4", "queue", 4),
                             ("tf_promise", "promise", 2)):
    TF_ARMS[_name + "_order"] = _tf(_mode, pause=_pause, cuts=False)
    TF_ARMS[_name + "_reopen"] = _tf(_mode, pause=_pause, reopen=True)
    TF_ARMS[_name + "_order_reopen"] = _tf(_mode, pause=_pause, cuts=False, reopen=True)

def _then_lns(build, build_seconds=2.0):
    """Constructor (fixed build budget) followed by value_lns for `seconds` (identical LNS)."""
    def arm(puzzle, prog, seconds, seed, st):
        from santa import value_lns
        built = _stage(st, "build", lambda *a, stats=None, **k: build(puzzle, prog, build_seconds, seed, stats),
                       prog)
        return _stage(st, "lns", value_lns.improve, built, puzzle, [built], time_limit=seconds, seed=seed)
    return arm


TF_ARMS["tf_beam_lns"] = _then_lns(TF_ARMS["tf_beam"])
TF_ARMS["bd_beam_bits_lns"] = _then_lns(lambda p, prog, s_, seed, st: arm_bd_beam_bits(p, prog, s_, seed, st))


ARMS = {"baseline": arm_baseline, "bd_search": arm_bd_search, "bd_beam_bits": arm_bd_beam_bits,
        **TF_ARMS, **BD2_ARMS, "lns": arm_lns, "pulse": arm_pulse,
        "pulse_hybrid": arm_pulse_hybrid, "dag": arm_dag, "dag_hybrid": arm_dag_hybrid}
NEEDS = {"lns": ["santa.value_lns"], "pulse": ["santa.pulse_repair"],
         "pulse_hybrid": ["santa.pulse_repair", "santa.value_lns"], "dag": ["santa.pulse_dag"],
         "dag_hybrid": ["santa.pulse_dag", "santa.value_lns"],
         "bd_search": ["santa.bd_mitm"], "bd_beam_bits": ["santa.bd_dist"],
         **{k: ["santa.target_pulse", "santa.bd_mitm"] for k in TF_ARMS},
         **{k: ["santa.bidir_pulse", "santa.target_pulse", "santa.bd_mitm"] for k in BD2_ARMS}}


LNS_ARMS = {"lns", "pulse_hybrid", "dag_hybrid", "tf_beam_lns", "bd_beam_bits_lns"}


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
    """Peak RSS of this process. Each job runs in its own forked child, so this is a per-job
    peak (it includes pages shared with the parent at fork time)."""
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


def _child(conn, args):
    try:
        conn.send(_job(args))
    finally:
        conn.close()


def run_jobs(jobs, workers, watchdog):
    """Run each job in its own killable process (fork), at most `workers` at a time. Yields
    (job, result, timed_out). A job exceeding `watchdog` wall seconds is killed; its result is
    None so the caller keeps the incumbent and reports an overrun."""
    import multiprocessing as mp
    from multiprocessing.connection import wait
    ctx = mp.get_context("fork")
    pending = list(jobs)
    running = {}
    while pending or running:
        while pending and len(running) < workers:
            job = pending.pop(0)
            r, w = ctx.Pipe(duplex=False)
            pr = ctx.Process(target=_child, args=(w, job), daemon=True)
            pr.start()
            w.close()
            running[r] = (pr, job, time.monotonic())
        ready = wait(list(running), timeout=0.2)
        for r in ready:
            pr, job, t0 = running.pop(r)
            try:
                res = r.recv()
            except EOFError:          # child died (e.g. OOM kill) without a result
                res = (job[0], job[1].id, None, "worker died without result", None,
                       time.monotonic() - t0, None, {})
            pr.join()
            r.close()
            yield job, res, False
        now = time.monotonic()
        for r in list(running):
            pr, job, t0 = running[r]
            if now - t0 > watchdog:
                pr.kill()
                pr.join()
                r.close()
                del running[r]
                yield job, (job[0], job[1].id, None, f"watchdog: killed after {watchdog:.1f}s",
                            None, now - t0, None, {}), True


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
    with open(set_path, newline="") as f:
        rows = list(csv.DictReader(f))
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


def main(argv=None):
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
    ap.add_argument("--watchdog", type=float, default=None,
                    help="kill a job after this many wall seconds (default 1.5*seconds+10)")
    a = ap.parse_args(argv)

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

    if not arms:
        raise SystemExit("no requested arm is available")
    # warm-up (numba compile) only when an LNS arm runs; recorded as cold-start cost
    w0 = time.monotonic()
    warm = (P[ids[0]], base[ids[0]]) if set(arms) & LNS_ARMS else None
    _init(warm)
    cold = time.monotonic() - w0
    watchdog = a.watchdog if a.watchdog else 1.5 * a.seconds + 10
    print(f"run {run_id} sha {sha} arms {arms} puzzles {len(ids)} cold-start {cold:.1f}s "
          f"(soft wall budget {a.seconds}s, watchdog {watchdog:.0f}s)", flush=True)

    jobs = [(arm, P[i], base[i], a.seconds, a.seed) for arm in arms for i in ids]
    raw = {arm: {} for arm in arms}      # valid outcomes as returned (may be longer)
    res = {arm: {} for arm in arms}      # retained: shorter of outcome and baseline
    flags = {arm: {"error": 0, "timeout": 0, "longer": 0, "stage_error": 0, "overrun": 0}
             for arm in arms}
    jl = open(out / "runs.jsonl", "a")
    for job, (arm, pid, prog, err, cpu, wall, peak, st), timed_out in run_jobs(jobs, a.workers, watchdog):
        b = len(base[pid])
        stage_err = {k: v["error"] for k, v in (st.get("stages") or {}).items() if v.get("error")}
        fallback = None
        if prog is None:
            fallback = "timeout" if timed_out else "error"
            kept = base[pid]
        else:
            raw[arm][pid] = prog
            if len(prog) > b:
                fallback = "longer"
                kept = base[pid]
            else:
                kept = prog
        if fallback:
            flags[arm][fallback] += 1
        if stage_err:
            flags[arm]["stage_error"] += 1
        if wall is not None and wall > a.seconds * 1.1 + 0.5:
            flags[arm]["overrun"] += 1
        status = ("timeout" if timed_out else "error" if prog is None else
                  "stage_error" if stage_err else "ok")
        res[arm][pid] = kept
        row = dict(run_id=run_id, git_sha=sha, config_digest=digest, puzzle_fingerprint=hashlib.sha1(
            repr((P[pid].starting_values, P[pid].targets, P[pid].value_limit)).encode()).hexdigest()[:10],
            id=pid, seed=a.seed, subset=Path(a.set).stem, arm=arm, scope="physical_program",
            budget_unit="soft_wall_seconds", budget=a.seconds, watchdog=watchdog,
            status=status, reason=err or (json.dumps(stage_err) if stage_err else None),
            raw_length=len(prog) if prog is not None else None, retained_length=len(kept),
            baseline_length=b, fallback_reason=fallback,
            cpu_seconds=None if cpu is None else round(cpu, 3), wall_seconds=round(wall, 3),
            peak_bytes=peak, weight=W[pid], stats=_jsonable(st))
        jl.write(json.dumps(row) + "\n")
        jl.flush()
    jl.close()

    print("soft wall-time screen (budgets are advisory; overruns and kills counted below)")
    print(f"{'arm':14s} {'valid':>7s} {'raw W/T/L':>11s} {'raw sum':>8s} {'retained':>9s} "
          f"{'weighted':>12s} {'saved_w':>9s}  fallbacks")
    bw = sum(W[i] * len(base[i]) for i in ids)
    summary = {}
    for arm in arms:
        full = dict(base)
        full.update(res[arm])
        write_submission(out / f"{arm}.csv", {k: v for k, v in full.items() if k in P})
        valid = [i for i in ids if i in raw[arm]]
        rw = sum(len(raw[arm][i]) < len(base[i]) for i in valid)
        rl = sum(len(raw[arm][i]) > len(base[i]) for i in valid)
        rsum = sum(len(raw[arm][i]) for i in valid)
        ret = sum(len(res[arm][i]) for i in ids)
        wt = sum(W[i] * len(res[arm][i]) for i in ids)
        summary[arm] = dict(valid=len(valid), n=len(ids), raw_wins=rw, raw_ties=len(valid) - rw - rl,
                            raw_losses=rl, raw_sum=rsum, retained_sum=ret, weighted=wt,
                            saved_weighted=bw - wt, **flags[arm])
        fb = " ".join(f"{k}={v}" for k, v in flags[arm].items() if v)
        print(f"{arm:14s} {len(valid):3d}/{len(ids):<3d} {rw:3d}/{len(valid) - rw - rl}/{rl:<3d} {rsum:8d} "
              f"{ret:9d} {wt:12,.0f} {bw - wt:9,.0f}  {fb}")
    return summary


if __name__ == "__main__":
    main()
