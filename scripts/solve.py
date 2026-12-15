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
from santa.solver import solve  # noqa: E402
from santa.verify import check_program  # noqa: E402


class _Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def _work(args):
    """Solve one puzzle; on error/timeout return None (caller falls back)."""
    puzzle, budget, beam, timeout = args
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(timeout)
    try:
        prog = solve(puzzle, budget=budget, beam=beam)
        n = check_program(puzzle, prog)  # raises if invalid
        return puzzle.id, prog, n
    except Exception as e:  # noqa: BLE001  (includes _Timeout, RecursionError)
        return puzzle.id, None, f"{type(e).__name__}: {e}"[:200]
    finally:
        signal.alarm(0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--out", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--budget", type=int, default=3000)
    ap.add_argument("--beam", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=20, help="seconds per puzzle")
    ap.add_argument("--keep-best", default=None,
                    help="existing submission; keep its program when it is shorter")
    a = ap.parse_args()

    puzzles = load_puzzles(a.puzzles)[: a.limit]
    t0 = time.time()
    with Pool(a.workers) as pool:
        results = pool.map(_work, [(p, a.budget, a.beam, a.timeout) for p in puzzles], chunksize=4)
    progs = {pid: prog for pid, prog, _ in results if prog is not None}
    failed = [(pid, err) for pid, prog, err in results if prog is None]
    print(f"solver failures/timeouts: {len(failed)}", failed[:5])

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
