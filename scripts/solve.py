"""Solve a puzzle file, verify every program, write a submission CSV.

Usage:
    python scripts/solve.py --puzzles data/puzzles.csv --out submissions/v1.csv
    python scripts/solve.py --puzzles data/practice_puzzles.csv --limit 50
"""
from __future__ import annotations

import argparse
import signal
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.policies import POLICIES  # noqa: E402
from santa.verify import check_program  # noqa: E402


class _Timeout(BaseException):  # not Exception: policies must not swallow it
    pass


def _alarm(signum, frame):
    raise _Timeout()


def _run_policy(name, puzzle, timeout):
    """Run one policy under a time limit; return a verified program or an error."""
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(timeout)
    try:
        prog = POLICIES[name](puzzle)
        check_program(puzzle, prog)  # raises if invalid
        return prog, None
    except (Exception, _Timeout) as e:  # noqa: BLE001  (incl. RecursionError)
        return None, f"{name}: {type(e).__name__}: {e}"[:200]
    finally:
        signal.alarm(0)


def _work(args):
    """Run every selected policy on one puzzle and keep the shortest valid program."""
    puzzle, names, timeout = args
    best, best_name, errors = None, None, []
    for name in names:
        prog, err = _run_policy(name, puzzle, timeout)
        if err:
            errors.append(err)
        elif best is None or len(prog) < len(best):
            best, best_name = prog, name
    return puzzle.id, best, best_name, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--out", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--policies", default=",".join(POLICIES),
                    help="comma-separated policy names (default: all registered)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=20, help="seconds per puzzle")
    ap.add_argument("--keep-best", default=None,
                    help="existing submission; keep its program when it is shorter")
    a = ap.parse_args()

    puzzles = load_puzzles(a.puzzles)[: a.limit]
    t0 = time.time()
    with Pool(a.workers) as pool:
        names = a.policies.split(",")
        results = pool.map(_work, [(p, names, a.timeout) for p in puzzles], chunksize=4)
    progs = {pid: prog for pid, prog, _, _ in results if prog is not None}
    errors = [e for *_, errs in results for e in errs]
    print(f"policy failures/timeouts: {len(errors)}", errors[:5])
    wins = defaultdict(int)
    for _, prog, name, _ in results:
        if prog is not None:
            wins[name] += 1
    print("puzzles won per policy:", dict(wins))

    if a.keep_best:
        prev = load_submission(a.keep_best)
        byid = {p.id: p for p in puzzles}
        swapped = 0
        for pid, prog in prev.items():
            if pid in byid and (pid not in progs or len(prog) < len(progs[pid])):
                check_program(byid[pid], prog)
                progs[pid] = prog
                swapped += 1
        print(f"kept {swapped} shorter programs from {a.keep_best}")

    missing = [p.id for p in puzzles if p.id not in progs]
    if missing:
        print(f"WARNING: {len(missing)} puzzles have no program (pass --keep-best)")
    total = sum(len(p) for p in progs.values())
    lb = sum(len(set(p.targets) - set(p.starting_values)) for p in puzzles)
    print(f"puzzles={len(puzzles)} score={total} lower_bound={lb} "
          f"ratio={total / lb:.2f} time={time.time() - t0:.0f}s")
    if puzzles[0].family:
        fam = defaultdict(lambda: [0, 0])
        for p in puzzles:
            fam[p.family][0] += len(progs.get(p.id, []))
            fam[p.family][1] += len(set(p.targets) - set(p.starting_values))
        for f, (s, l) in sorted(fam.items()):
            print(f"  {f:15s} score={s:7d} lb={l:6d} ratio={s / l:.2f}")
    if a.out and missing:
        sys.exit("refusing to write a submission with missing puzzles")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        write_submission(a.out, progs)
        print("wrote", a.out)


if __name__ == "__main__":
    main()
