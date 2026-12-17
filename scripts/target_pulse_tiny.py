"""Tiny exact reference benchmark for the target-first engines (5,430 cases).

Cases: starts of size 1-2 from 1..10, 1-3 targets from the rest, limit 10 (Appendix A family).
For each arm: every answer is checked against the independent BFS reference
(tests/pulse_reference.relaxed_helpers) and every witness is replayed. Reported per arm:
expansions and counters, CPU seconds (time.process_time, min over --repeat untraced passes), max per-case
peak traced memory (tracemalloc pass), definitive decisions per CPU second.

    PYTHONPATH=src python3 scripts/target_pulse_tiny.py --arms join2_bound join2_bound_dom
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.pulse_types import replay_recipes  # noqa: E402

LIMIT = 10


def cases():
    V = range(1, LIMIT + 1)
    for size in (1, 2):
        for s in combinations(V, size):
            for m in (1, 2, 3):
                for t in combinations([v for v in V if v not in s], m):
                    yield frozenset(s), frozenset(t)


def _exact(**kw):
    from santa.target_pulse import exact_search
    return lambda S, T: exact_search(S, T, LIMIT, LIMIT - len(S), **kw)


def _bidir(arm, **kw):
    def run(S, T):
        from santa.bidir_pulse import bidir_exact
        return bidir_exact(S, T, LIMIT, LIMIT - len(S), arm=arm, **kw)
    return run


ARMS = {
    "backward": _exact(),
    "backward_dom": _exact(dominance=True),
    "ordered": _exact(order=True),
    "ordered_dom": _exact(order=True, dominance=True),
    "join2_bound": _exact(order=True, join=2, bound=True),
    "join2_bound_dom": _exact(order=True, join=2, bound=True, dominance=True),
    "bd_start": _bidir("start"),
    "bd_meet": _bidir("meet"),
    "bd_bridge": _bidir("bridge"),
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="+", default=list(ARMS))
    ap.add_argument("--json", default=None)
    ap.add_argument("--repeat", type=int, default=3, help="CPU = min over repeated untraced passes")
    a = ap.parse_args(argv)
    all_cases = list(cases())
    assert len(all_cases) == 5430
    want = {}
    for S, T in all_cases:
        h = relaxed_helpers(S, T, LIMIT, contract=True)
        want[S, T] = None if h is None else len(T) + h
    rows = []
    for name in a.arms:
        fn = ARMS[name]
        tot = Counter()
        t0 = time.process_time()
        for S, T in all_cases:
            w, recs, st = fn(S, T)
            if w != want[S, T]:
                raise SystemExit(f"{name}: {sorted(S)} -> {sorted(T)} got {w} want {want[S, T]}")
            if w is not None:
                if not T <= replay_recipes(S, recs, LIMIT) or len(recs) > w:
                    raise SystemExit(f"{name}: bad witness {sorted(S)} -> {sorted(T)}")
            tot.update({k: v for k, v in st.items() if isinstance(v, (int, float))})
        cpu = time.process_time() - t0
        for _ in range(a.repeat - 1):
            t0 = time.process_time()
            for S, T in all_cases:
                fn(S, T)
            cpu = min(cpu, time.process_time() - t0)
        peak = 0
        for S, T in all_cases:
            tracemalloc.start()
            fn(S, T)
            peak = max(peak, tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
        row = dict(arm=name, cases=len(all_cases), cpu_s=round(cpu, 3),
                   decisions_per_cpu_s=round(len(all_cases) / cpu, 1),
                   peak_case_kib=round(peak / 1024, 1),
                   lookup_cpu_s=round(tot.pop("lookup_ns", 0) / 1e9, 3), **dict(tot))
        rows.append(row)
        print(json.dumps(row), flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    return rows


if __name__ == "__main__":
    main()
