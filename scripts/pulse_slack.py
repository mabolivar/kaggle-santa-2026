"""U3 (pulse_slack) ablation driver: projected-demand bounds in exact reverse search.

Subcommands
  tiny    all arms on the 5,430 tiny cases (limit 10). Every answer is compared with the
          independent BFS (tests/pulse_reference.relaxed_helpers), every witness is replayed,
          and with --verify-cuts every projection cut is checked against independent truth:
          (a) the cut state D needs more than `left` writes from S, (b) the projection Q needs
          more than s helpers from S | (D - Q). CPU = min over --repeat passes (process time,
          arms interleaved per pass, reuse caches live for one search call only).
  caps    deterministic node-cap sweep (exact_search ticks plus oracle nodes plus closures share
          one Limits): decided vs unknown per arm; decided answers are checked against BFS.

    PYTHONPATH=src python3 scripts/pulse_slack.py tiny --repeat 5 --verify-cuts
    flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_slack.py tiny --repeat 5
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.pulse_slack import ARMS, run_arm  # noqa: E402
from santa.pulse_types import Limits, replay_recipes  # noqa: E402
from target_pulse_tiny import cases  # noqa: E402

LIMIT = 10
OUT = ROOT / "submissions" / "pulse_slack"
DEFAULT_ARMS = list(ARMS)


def truth():
    want = {}
    for S, T in cases():
        h = relaxed_helpers(S, T, LIMIT, contract=True)
        want[S, T] = None if h is None else len(T) + h
    return want


class CutChecker:
    """Independent truth for logged cuts, cached per context."""

    def __init__(self):
        self.state = {}
        self.proj = {}
        self.checked = 0

    def check(self, S, D, left, Q, s):
        k = (S, D)
        if k not in self.state:
            h = relaxed_helpers(S, D, LIMIT, contract=True)
            self.state[k] = None if h is None else len(D) + h
        w = self.state[k]
        if w is not None and w <= left:
            return f"state {sorted(S)} D={sorted(D)} left={left} reachable in {w}"
        k2 = (S | (D - Q), Q)
        if k2 not in self.proj:
            self.proj[k2] = relaxed_helpers(S | (D - Q), Q, LIMIT, contract=True)
        h = self.proj[k2]
        if h is not None and h <= s:
            return f"projection {sorted(Q)} of D={sorted(D)} from {sorted(S)} needs {h} <= s={s}"
        self.checked += 1
        return None


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_tiny(a):
    all_cases = list(cases())
    assert len(all_cases) == 5430
    want = truth()
    OUT.mkdir(parents=True, exist_ok=True)
    rows_path = OUT / f"tiny_cases{a.tag}.jsonl"
    checker = CutChecker()
    tot = {n: Counter() for n in a.arms}
    bad = []
    # pass 0: correctness + counters + per-case rows (not timed)
    with open(rows_path, "w") as fh:
        for name in a.arms:
            for S, T in all_cases:
                log = [] if a.verify_cuts else None
                w, recs, st, status = run_arm(name, S, T, LIMIT, LIMIT - len(S), log=log)
                ok = status == "decided" and w == want[S, T]
                if ok and w is not None:
                    ok = T <= replay_recipes(S, recs, LIMIT) and len(recs) <= w
                if not ok:
                    bad.append((name, sorted(S), sorted(T), w, want[S, T]))
                for D, left, Q, s in (log or ()):
                    err = checker.check(S, D, left, Q, s)
                    if err:
                        bad.append((name, sorted(S), sorted(T), "cut", err))
                c = {k: v for k, v in st.items() if isinstance(v, (int, float))}
                tot[name].update(c)
                tot[name]["cases"] += 1
                fh.write(json.dumps(dict(arm=name, S=sorted(S), T=sorted(T), writes=w,
                                         want=want[S, T], status=status,
                                         expanded=c.get("expanded", 0), calls=c.get("calls", 0),
                                         proj_cuts=c.get("proj_cuts", 0),
                                         oracle_calls=c.get("oracle_calls", 0),
                                         closure_calls=c.get("closure_calls", 0))) + "\n")
    print(f"correctness: {len(bad)} discrepancies; cuts verified: {checker.checked}", flush=True)
    for b in bad[:20]:
        print("  BAD", b)
    # timed passes
    cpu = {n: float("inf") for n in a.arms}
    wall = {n: float("inf") for n in a.arms}
    for rep in range(a.repeat):
        order = a.arms[rep % len(a.arms):] + a.arms[:rep % len(a.arms)]
        for name in order:
            t0, w0 = time.process_time(), time.perf_counter()
            for S, T in all_cases:
                run_arm(name, S, T, LIMIT, LIMIT - len(S))
            cpu[name] = min(cpu[name], time.process_time() - t0)
            wall[name] = min(wall[name], time.perf_counter() - w0)
    rows = []
    for name in a.arms:
        c = tot[name]
        row = dict(arm=name, cases=c["cases"], cpu_s=round(cpu[name], 3), wall_s=round(wall[name], 3),
                   decisions_per_cpu_s=round(len(all_cases) / cpu[name], 1),
                   proj_cpu_s=round(c.pop("proj_cpu_ns", 0) / 1e9, 3),
                   **{k: v for k, v in sorted(c.items()) if k not in ("cases", "lookup_ns")})
        rows.append(row)
        print(json.dumps(row), flush=True)
    summ = OUT / f"tiny_summary{a.tag}.json"
    summ.write_text(json.dumps(dict(rows=rows, discrepancies=bad, cuts_verified=checker.checked,
                                    repeat=a.repeat, rows_file=str(rows_path.relative_to(ROOT)),
                                    rows_sha256=sha(rows_path)), indent=1))
    print("rows", rows_path, sha(rows_path))
    return 1 if bad else 0


def cmd_caps(a):
    all_cases = list(cases())
    want = truth()
    OUT.mkdir(parents=True, exist_ok=True)
    out = []
    bad = 0
    for cap in a.caps:
        for name in a.arms:
            c = Counter()
            t0 = time.process_time()
            for S, T in all_cases:
                lim = Limits(max_nodes=cap)
                w, recs, st, status = run_arm(name, S, T, LIMIT, LIMIT - len(S), limits=lim)
                c[status] += 1
                if status == "decided":
                    if w != want[S, T]:
                        bad += 1
                    elif w is None:
                        c["decided_infeasible"] += 1
                    else:
                        c["decided_feasible"] += 1
                        if not T <= replay_recipes(S, recs, LIMIT):
                            bad += 1
            row = dict(cap=cap, arm=name, cpu_s=round(time.process_time() - t0, 3), **c)
            out.append(row)
            print(json.dumps(row), flush=True)
    p = OUT / f"caps{a.tag}.json"
    p.write_text(json.dumps(dict(rows=out, discrepancies=bad), indent=1))
    print("discrepancies", bad, p, sha(p))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tiny")
    t.add_argument("--arms", nargs="+", default=DEFAULT_ARMS)
    t.add_argument("--repeat", type=int, default=3)
    t.add_argument("--verify-cuts", action="store_true")
    t.add_argument("--tag", default="")
    c = sub.add_parser("caps")
    c.add_argument("--arms", nargs="+", default=DEFAULT_ARMS)
    c.add_argument("--caps", nargs="+", type=int, default=[100, 300, 1000])
    c.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    if a.cmd == "tiny":
        return cmd_tiny(a)
    return cmd_caps(a)


if __name__ == "__main__":
    sys.exit(main())
