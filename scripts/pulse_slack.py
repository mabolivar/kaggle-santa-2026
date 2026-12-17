"""U3 (pulse_slack) ablation driver: projected-demand bounds in exact reverse search.

Subcommands
  tiny    all arms on the 5,430 tiny cases (limit 10). Every answer is compared with the
          independent BFS (tests/pulse_reference.relaxed_helpers), every witness is replayed,
          and with --verify-cuts every projection cut is checked against independent truth:
          (a) the cut state D needs more than `left` writes from S, (b) the projection Q needs
          more than s helpers from S | (D - Q). CPU = min over --repeat passes (process time,
          arms interleaved per pass, reuse caches live for one search call only).
  repair  frozen sample of real window-repair helper queries (v18 on the dev30 manifest IDs, the
          windows pulse_repair.improve asks, k <= 2): full decide vs projection screen vs screen
          then full decide, each with the same per-query cap; any disagreement is a discrepancy.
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
DEFAULT_ARMS = [a for a in ARMS if not a.startswith(("join3", "join4"))]  # the 18 ablation arms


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


def build_sample(a):
    """Frozen sample of real window-repair queries: v18 programs on the dev30 manifest IDs,
    windows of sizes 2..24 with allowance k = w - 1 - B in {0, 1, 2} and schedulable exits
    (exactly the windows pulse_repair.improve would ask), --per-id drawn with seed --seed."""
    import random
    from santa.io import load_puzzles, load_submission
    from santa.pulse_repair import Window, trace
    from santa.verify import check_program
    ids = json.loads(Path(a.manifest).read_text())["dev30_ids"]
    puzzles = {p.id: p for p in load_puzzles(ROOT / "data" / "puzzles.csv")}
    sub = load_submission(ROOT / "submissions" / "v18.csv")
    rng = random.Random(a.seed)
    out = []
    for pid in ids:
        p, prog = puzzles[pid], sub[pid]
        check_program(p, prog)
        snaps, vals = trace(p, prog)
        n = len(prog)
        cands = []
        for w in range(2, 25):
            for lo in range(0, n - w + 1):
                win = Window(p, prog, snaps, vals, lo, lo + w)
                k = w - 1 - win.B
                if 0 <= k <= 2 and win.dup_ok:
                    g = sorted(win.D - win.S)
                    if g:
                        cands.append(dict(id=pid, lo=lo, hi=lo + w, k=k, limit=p.value_limit,
                                          S=sorted(win.S), G=g))
        rng.shuffle(cands)
        out.extend(sorted(cands[: a.per_id], key=lambda c: (c["lo"], c["hi"])))
    return out


def cmd_repair(a):
    from santa.helper_pulse import decide
    from santa.pulse_slack import ProjectionCache, project_query
    from santa.pulse_types import Query
    OUT.mkdir(parents=True, exist_ok=True)
    sample_path = OUT / f"repair_sample{a.tag}.jsonl"
    if a.build or not sample_path.exists():
        rows = build_sample(a)
        tmp = sample_path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.rename(sample_path)
    sample = [json.loads(x) for x in sample_path.read_text().splitlines()]
    print(f"sample {len(sample)} queries sha256 {sha(sample_path)}", flush=True)
    res_path = OUT / f"repair_rows{a.tag}.jsonl"
    agg = {arm: Counter() for arm in ("full", "proj", "proj_full")}
    bad = []
    with open(res_path, "w") as fh:
        for i, c in enumerate(sample):
            S, G, k, lim = frozenset(c["S"]), frozenset(c["G"]), c["k"], c["limit"]
            q = Query(S, G, G, lim)
            row = dict(c, S=len(c["S"]), G=len(c["G"]))
            # control: full decide with the whole cap
            t0 = time.process_time()
            d = decide(q, k, Limits.seconds(a.cap))
            row["full"] = d.status
            row["full_cpu"] = round(time.process_time() - t0, 5)
            if d.status == "feasible":
                if not G <= replay_recipes(S, d.recipes, lim):
                    bad.append((i, "full witness does not replay"))
            # projection screen alone, same cap
            t0 = time.process_time()
            ps, Q, pst = project_query(q, k, Limits.seconds(a.cap), qmax=a.qmax,
                                       reuse=ProjectionCache())
            row["proj"] = ps
            row["proj_Q"] = sorted(Q) if Q else None
            row["proj_calls"] = pst["oracle_calls"]
            row["proj_cpu"] = round(time.process_time() - t0, 5)
            # screen then full decide, sharing one total cap
            t0 = time.process_time()
            lim2 = Limits.seconds(a.cap)
            ps2, _, _ = project_query(q, k, lim2, qmax=a.qmax, reuse=ProjectionCache())
            if ps2 == "infeasible":
                pf = "infeasible"
            else:
                pf = decide(q, k, Limits(deadline=lim2.deadline)).status
            row["proj_full"] = pf
            row["proj_full_cpu"] = round(time.process_time() - t0, 5)
            # soundness against the control whenever both are complete
            for arm in ("proj", "proj_full"):
                if row[arm] == "infeasible" and d.status == "feasible":
                    bad.append((i, f"{arm} infeasible but full decide feasible"))
                if row[arm] == "feasible" and d.status == "infeasible":
                    bad.append((i, f"{arm} feasible but full decide infeasible"))
            for arm in agg:
                agg[arm][row[arm]] += 1
                agg[arm]["cpu"] += row[arm + "_cpu"] if arm != "full" else row["full_cpu"]
                agg[arm][f"k{k}_{row[arm]}"] += 1
            agg["proj"]["oracle_calls"] += pst["oracle_calls"]
            fh.write(json.dumps(row) + "\n")
    summary = dict(sample=str(sample_path.relative_to(ROOT)), sample_sha256=sha(sample_path),
                   rows=str(res_path.relative_to(ROOT)), rows_sha256=sha(res_path),
                   cap_s=a.cap, qmax=a.qmax, per_id=a.per_id, seed=a.seed, discrepancies=bad,
                   agg={k: {kk: (round(v, 3) if isinstance(v, float) else v)
                            for kk, v in sorted(c.items())} for k, c in agg.items()})
    (OUT / f"repair_summary{a.tag}.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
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
    r = sub.add_parser("repair")
    r.add_argument("--manifest", default="/home/user/wt/manifest.json")
    r.add_argument("--per-id", type=int, default=8)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--cap", type=float, default=0.5, help="seconds per query and arm")
    r.add_argument("--qmax", type=int, default=1)
    r.add_argument("--build", action="store_true", help="rebuild the frozen sample")
    r.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    if a.cmd == "tiny":
        return cmd_tiny(a)
    if a.cmd == "repair":
        return cmd_repair(a)
    return cmd_caps(a)


if __name__ == "__main__":
    sys.exit(main())
