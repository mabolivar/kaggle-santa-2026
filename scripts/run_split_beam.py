"""Run split_beam on every puzzle with mean target bits >= --min-bits (resumable), write a partial CSV.

    NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/run_split_beam.py --lns 0 \
        --out submissions/split_beam.csv [--ctg bits|learned] [--shard i/n]

4 CPUs: one process per shard with its own --out (submissions/split_beam_s{k}.csv, k = 0..3, --shard k/4), then
    python scripts/run_split_beam.py --merge 'submissions/split_beam_s*.csv.jsonl' --out submissions/split_beam.csv

Each verified program is appended to <out>.jsonl as it is produced, so the run can be killed and resumed.
The CSV holds only puzzles with a verified split_beam program (it is NOT a full submission); the summary
reports sum over all 1000 puzzles of min(split_beam, v16) against v16.
"""
from __future__ import annotations

import argparse
import json
import math
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa.io import load_puzzles, load_submission, write_submission  # noqa: E402
from santa.split_beam import solve  # noqa: E402
from santa.verify import check_program  # noqa: E402


class _Timeout(BaseException):  # not Exception: the solver must not swallow it
    pass


def _alarm(signum, frame):
    raise _Timeout()


def mean_bits(p):
    ts = [t for t in p.targets if t not in p.starting_values]
    return sum(math.log2(t) for t in ts) / max(1, len(ts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--ref", default="submissions/v16.csv")
    ap.add_argument("--out", default="submissions/split_beam.csv")
    ap.add_argument("--min-bits", type=float, default=30.0)
    ap.add_argument("--lns", type=float, default=0.0, help="value_lns seconds after construction")
    ap.add_argument("--ctg", default="bits")
    ap.add_argument("--kw", default="", help="extra solve() kwargs, e.g. 'width=16,pwidth=4' or 'K=(112,96),beta=5.0'")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per puzzle, then skip it")
    ap.add_argument("--merge", default=None, help="glob of shard .jsonl logs: only merge them into --out")
    a = ap.parse_args()
    k, n = map(int, a.shard.split("/"))
    P = load_puzzles(a.puzzles)
    ref = load_submission(a.ref)
    todo = [p for p in P if mean_bits(p) >= a.min_bits][k::n]
    log = Path(a.out + ".jsonl")
    done = {}
    import glob
    for fn in (sorted(glob.glob(a.merge)) if a.merge else [str(log)] if log.exists() else []):
        for line in Path(fn).read_text().splitlines():
            r = json.loads(line)
            if r["id"] not in done or r["len"] < done[r["id"]]["len"]:
                done[r["id"]] = r
    if a.merge:
        todo = []
    print(f"{len(todo)} puzzles, {len(done)} already done", flush=True)
    t0 = time.time()
    with log.open("a") as f:
        for i, p in enumerate(todo):
            if p.id in done:
                continue
            ts = time.time()
            signal.signal(signal.SIGALRM, _alarm)
            signal.alarm(a.timeout)
            try:
                prog = solve(p, ctg=a.ctg, **eval('dict(' + a.kw + ')'))
                if a.lns > 0:
                    from santa.value_lns import improve
                    prog = improve(p, [prog], time_limit=a.lns, seed=0)
                check_program(p, prog)
            except (Exception, _Timeout) as e:  # noqa: BLE001
                print(p.id, "ERR", repr(e)[:200], flush=True)
                continue
            finally:
                signal.alarm(0)
            r = {"id": p.id, "len": len(prog), "ref": len(ref[p.id]), "t": round(time.time() - ts, 1),
                 "program": [list(x) for x in prog]}
            f.write(json.dumps(r) + "\n")
            f.flush()
            done[p.id] = r
            print(f"[{i + 1}/{len(todo)}] {p.id} {r['len']} ref {r['ref']} {r['t']}s "
                  f"elapsed {time.time() - t0:.0f}s", flush=True)
    progs = {}
    Pd = {p.id: p for p in P}
    for pid, r in done.items():
        prog = [tuple(x) for x in r["program"]]
        check_program(Pd[pid], prog)
        progs[pid] = prog
    write_submission(a.out, progs)
    w = sum(len(progs[i]) < len(ref[i]) for i in progs)
    l = sum(len(progs[i]) > len(ref[i]) for i in progs)
    tot_ref = sum(len(v) for v in ref.values())
    tot_min = sum(min(len(ref[i]), len(progs[i])) if i in progs else len(ref[i]) for i in ref)
    sb = sum(len(progs[i]) for i in progs)
    rf = sum(len(ref[i]) for i in progs)
    print(f"split_beam on {len(progs)} puzzles: {sb} vs ref {rf} (W/L {w}/{l}); "
          f"per-puzzle min over all: {tot_min} vs ref {tot_ref} ({tot_min - tot_ref:+d})")


if __name__ == "__main__":
    main()
