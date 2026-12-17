"""Post-optimise submissions: path relinking + R&R descent, then value-set LNS.

Builds, for every puzzle, a pool of valid programs from several submission CSVs, runs
santa.path_relinking.improve (`pr`) and/or santa.value_lns.improve (`lns`) on it and keeps the
shortest verified program. With `--method both` (default) path relinking gets at most
`--pr-share` of the per-puzzle time and LNS the rest of the clock, starting from the PR result
plus the pool.

    python3 scripts/improve.py --inputs submissions/v11_pr.csv submissions/star_match.csv ... \
        --out submissions/v12.csv --time 30 --workers 4
"""
from __future__ import annotations

import argparse
import signal
import sys
import time
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import value_lns  # noqa: E402
from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.path_relinking import improve as pr_improve  # noqa: E402
from santa.verify import check_program  # noqa: E402


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def _valid(puzzle, prog):
    try:
        check_program(puzzle, prog)
        return True
    except Exception:
        return False


def _work(args):
    puzzle, pool, time_limit, opts = args
    t_end = time.time() + time_limit
    pool = [p for p in pool if _valid(puzzle, p)]
    best = min(pool, key=len)
    errors = []
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(int(time_limit * 3) + 5)  # hard stop if a method overruns
    try:
        if opts["method"] in ("pr", "both"):
            share = time_limit if opts["method"] == "pr" else opts["pr_share"] * time_limit
            try:
                prog, _ = pr_improve(puzzle, pool, time_limit=share)
                prog = [tuple(i) for i in prog]
                if len(prog) < len(best) and _valid(puzzle, prog):
                    best = prog
            except Exception as e:
                errors.append(f"pr: {e!r}")
        if opts["method"] in ("lns", "both"):
            left = t_end - time.time()
            if left > 0.05 and len(best) > 0:
                st = {}
                try:
                    prog = value_lns.improve(puzzle, [best] + pool, time_limit=left, seed=opts["seed"],
                                             lineages=opts["lineages"], stats=st)
                    prog = [tuple(i) for i in prog]
                    if len(prog) < len(best) and _valid(puzzle, prog):
                        best = prog
                except Exception as e:
                    errors.append(f"lns: {e!r}")
                if "last_error" in st:
                    errors.append(f"lns: {st['last_error']}")
        if opts["method"] in ("pulse", "pulse_hybrid"):
            from santa import pulse_repair   # opt-in Pulse window repair (plan U3)
            if opts["method"] == "pulse_hybrid":
                st = {}
                try:
                    prog = value_lns.improve(puzzle, [best] + pool, time_limit=time_limit / 2,
                                             seed=opts["seed"], stats=st)
                    prog = [tuple(i) for i in prog]
                    if len(prog) < len(best) and _valid(puzzle, prog):
                        best = prog
                except Exception as e:
                    errors.append(f"lns: {e!r}")
            left = t_end - time.time()
            if left > 0.05:
                try:
                    prog = pulse_repair.improve(puzzle, best, time_limit=left, seed=opts["seed"])
                    if len(prog) < len(best) and _valid(puzzle, prog):
                        best = prog
                except Exception as e:
                    errors.append(f"pulse: {e!r}")
    except _Timeout:
        errors.append("timeout")
    finally:
        signal.alarm(0)
    return puzzle.id, best, errors


def _init_worker(puzzle, prog):
    value_lns.warmup(puzzle, prog)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--inputs", nargs="+", required=True, help="first file must cover every puzzle")
    ap.add_argument("--out", required=True)
    ap.add_argument("--time", type=float, default=10.0, help="seconds per puzzle (all methods)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--ids", nargs="+", default=None, help="only these puzzle ids (after --start/--limit)")
    ap.add_argument("--method", choices=("pr", "lns", "both", "pulse", "pulse_hybrid"), default="both")
    ap.add_argument("--pr-share", type=float, default=0.25,
                    help="with --method both: at most this fraction of --time for path relinking")
    ap.add_argument("--lineages", type=int, default=1, help="LNS start programs per puzzle")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    puzzles = load_puzzles(a.puzzles)
    subs = [load_submission(f) for f in a.inputs]
    base = subs[0]
    sel = puzzles[a.start: a.start + a.limit if a.limit else None]
    if a.ids:
        want = set(a.ids)
        sel = [p for p in sel if p.id in want]
    opts = dict(method=a.method, pr_share=a.pr_share, lineages=a.lineages, seed=a.seed)
    jobs = [(p, [s[p.id] for s in subs if p.id in s], a.time, opts) for p in sel]
    if a.method != "pr":  # compile / load the numba kernels once, outside the time budget
        value_lns.warmup(puzzles[0], base[puzzles[0].id])
    t0 = time.time()
    out = dict(base)
    n_err = 0
    done_before = done_after = 0
    init = (_init_worker, (puzzles[0], base[puzzles[0].id])) if a.method != "pr" else (None, ())
    with Pool(a.workers, initializer=init[0], initargs=init[1]) as pool:
        for i, (pid, prog, errors) in enumerate(pool.imap_unordered(_work, jobs), 1):
            done_before += len(base[pid])
            done_after += len(prog)
            out[pid] = prog
            if errors:
                n_err += 1
                print(f"{pid}: {'; '.join(errors)}", flush=True)
            if i % 50 == 0:
                print(f"{i}/{len(jobs)} {time.time() - t0:.0f}s  done so far: {done_before} -> {done_after} "
                      f"({100 * (done_after - done_before) / done_before:+.2f}%)", flush=True)
    before = sum(len(base[p.id]) for p in sel)
    after = sum(len(out[p.id]) for p in sel)
    print(f"selected puzzles: {before} -> {after} ({after - before:+d}); puzzles with errors: {n_err}")
    for p in puzzles:  # verify everything before writing
        check_program(p, out[p.id])
    print(f"total: {sum(len(out[p.id]) for p in puzzles)}")
    write_submission(a.out, out)


if __name__ == "__main__":
    main()
