"""Post-optimise submissions with path relinking + ruin-and-recreate descent.

Builds, for every puzzle, a pool of valid programs from several submission CSVs,
runs santa.path_relinking.improve on it and keeps the shortest verified program.

    python3 scripts/improve.py --inputs submissions/v9.csv submissions/v8.csv ... \
        --out submissions/v10.csv --time 10 --workers 4
"""
from __future__ import annotations

import argparse
import signal
import sys
import time
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.path_relinking import improve  # noqa: E402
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
    puzzle, pool, time_limit = args
    pool = [p for p in pool if _valid(puzzle, p)]
    best = min(pool, key=len)
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(int(time_limit * 3) + 5)  # hard stop if improve overruns
    try:
        prog, _ = improve(puzzle, pool, time_limit=time_limit)
        prog = [tuple(i) for i in prog]
        if len(prog) < len(best) and _valid(puzzle, prog):
            best = prog
    except (Exception, _Timeout):
        pass
    finally:
        signal.alarm(0)
    return puzzle.id, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--inputs", nargs="+", required=True, help="first file must cover every puzzle")
    ap.add_argument("--out", required=True)
    ap.add_argument("--time", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()

    puzzles = load_puzzles(a.puzzles)
    subs = [load_submission(f) for f in a.inputs]
    base = subs[0]
    sel = puzzles[a.start: a.start + a.limit if a.limit else None]
    jobs = [(p, [s[p.id] for s in subs if p.id in s], a.time) for p in sel]
    t0 = time.time()
    out = dict(base)
    with Pool(a.workers) as pool:
        for i, (pid, prog) in enumerate(pool.imap_unordered(_work, jobs), 1):
            out[pid] = prog
            if i % 50 == 0:
                print(f"{i}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
    before = sum(len(base[p.id]) for p in sel)
    after = sum(len(out[p.id]) for p in sel)
    print(f"selected puzzles: {before} -> {after} ({after - before:+d})")
    for p in puzzles:  # verify everything before writing
        check_program(p, out[p.id])
    print(f"total: {sum(len(out[p.id]) for p in puzzles)}")
    write_submission(a.out, out)


if __name__ == "__main__":
    main()
