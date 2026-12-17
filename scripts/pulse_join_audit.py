"""U5 driver. Usage (dev30, serial, under the bench lock):

  flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_join_audit.py \
      --out submissions/pulse_join_audit/run1
Writes controls.jsonl (untraced start/meet/bridge), traced.jsonl (traced meet/bridge + replay).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa.bidir_pulse import bidir_construct  # noqa: E402
from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.pulse_join_audit import Trace, replay, traced_construct  # noqa: E402
from santa.verify import check_program  # noqa: E402


def live(a, ids, P, v18, out):
    from santa.pulse_join_audit import traced_construct as tc
    fl = open(out / "live.jsonl", "w")
    for pid in ids:
        p = P[pid]
        for name, fn in (("start", lambda st: bidir_construct(p, arm="start", seconds=a.seconds, seed=a.seed, stats=st)),
                         ("bridge", lambda st: bidir_construct(p, arm="bridge", seconds=a.seconds, seed=a.seed, stats=st, bridge=2)),
                         ("bridge_rep", lambda st: bidir_construct(p, arm="bridge", seconds=a.seconds, seed=a.seed, stats=st, bridge=2)),
                         ("bridge_cost", lambda st: tc(p, "bridge", a.seconds, a.seed, stats=st, bridge=2, rank="cost"))):
            st = Counter()
            c0, w0 = time.process_time(), time.perf_counter()
            prog = fn(st)
            cpu, wall = time.process_time() - c0, time.perf_counter() - w0
            ok = prog is not None
            if ok:
                try:
                    check_program(p, prog)
                except Exception:  # noqa: BLE001
                    ok = False
            fl.write(json.dumps(dict(id=pid, arm=name, len=len(prog) if ok else None, valid=ok, v18=len(v18[pid]),
                                     cpu=round(cpu, 3), wall=round(wall, 3),
                                     stats={k: v for k, v in st.items() if isinstance(v, (int, float, str))})) + "\n")
            fl.flush()
        print(pid, flush=True)


def aggregate(out):
    """Markdown tables from controls.jsonl and traced.jsonl."""
    out = Path(out)
    C = [json.loads(l) for l in open(out / "controls.jsonl")]
    T = [json.loads(l) for l in open(out / "traced.jsonl")]
    L = {}
    for r in C:
        L.setdefault(r["arm"], {})[r["id"]] = r
    lines = ["| arm | valid | raw sum | W/T/L vs start | CPU s | max wall s | direct_meets | meet_pruned | verified | improved |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for arm in ("start", "meet", "bridge"):
        rows = L.get(arm, {})
        ok = [i for i, r in rows.items() if r["valid"] and L["start"].get(i, {}).get("valid")]
        w = sum(rows[i]["len"] < L["start"][i]["len"] for i in ok)
        l = sum(rows[i]["len"] > L["start"][i]["len"] for i in ok)
        sm = lambda k: sum(r["stats"].get(k, 0) for r in rows.values())  # noqa: E731
        lines.append(f"| {arm} | {len(ok)}/{len(rows)} | {sum(rows[i]['len'] for i in ok)} | {w}/{len(ok)-w-l}/{l} | "
                     f"{sum(r['cpu'] for r in rows.values()):.1f} | {max(r['wall'] for r in rows.values()):.2f} | "
                     f"{sm('direct_meets')} | {sm('meet_pruned')} | {sm('verified_direct')+sm('verified_bridge')} | "
                     f"{sm('improved_by_direct')+sm('improved_by_bridge')} |")
    lines += ["", "Traced runs (hooked copy) and replay counters, summed over IDs:", ""]
    for arm in ("meet", "bridge"):
        rows = [r for r in T if r["arm"] == arm]
        tot = Counter()
        for r in rows:
            for k, v in r["replay"].items():
                tot[k] += v
            for k, v in r["trace"].items():
                if isinstance(v, int):
                    tot["trace_" + k] += v
            for k in ("direct_meets", "meet_pruned", "verified_direct", "verified_bridge", "bridge_queries"):
                tot["stat_" + k] += r["stats"].get(k, 0)
            tot["raw_len"] += r["len"] or 0
            tot["invalid"] += 0 if r["valid"] else 1
            tot["cpu"] += r["cpu"]
        lines.append(f"**{arm}**: " + ", ".join(f"{k}={round(v,2) if isinstance(v,float) else v}" for k, v in sorted(tot.items())))
        lines.append("")
    print("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--aggregate")
    ap.add_argument("--set", default=str(ROOT / "subsets/dev30.csv"))
    ap.add_argument("--puzzles", default=str(ROOT / "data/puzzles.csv"))
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--cpu-cap", type=float, default=2.0)
    ap.add_argument("--skip-controls", action="store_true")
    ap.add_argument("--live", action="store_true", help="paired live screen: start, bridge, bridge again, bridge+cost rank")
    a = ap.parse_args(argv)
    if a.aggregate:
        return aggregate(a.aggregate)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = [r["id"] for r in csv.DictReader(open(a.set))]
    if a.ids:
        ids = a.ids
    P = {p.id: p for p in load_puzzles(a.puzzles)}
    v18 = load_submission(ROOT / "submissions/v18.csv")
    if a.live:
        return live(a, ids, P, v18, out)
    fc = open(out / "controls.jsonl", "w")
    ft = open(out / "traced.jsonl", "w")
    for pid in ids:
        p = P[pid]
        v18len = len(v18[pid])
        final = {}
        if not a.skip_controls:
            for arm in ("start", "meet", "bridge"):
                st = Counter()
                c0, w0 = time.process_time(), time.perf_counter()
                prog = bidir_construct(p, arm=arm, seconds=a.seconds, seed=a.seed, stats=st, bridge=2)
                cpu, wall = time.process_time() - c0, time.perf_counter() - w0
                ok = prog is not None
                if ok:
                    try:
                        check_program(p, prog)
                    except Exception:  # noqa: BLE001
                        ok = False
                final[arm] = len(prog) if ok else None
                fc.write(json.dumps(dict(id=pid, arm=arm, len=final[arm], valid=ok, v18=v18len,
                                         cpu=round(cpu, 3), wall=round(wall, 3),
                                         stats={k: v for k, v in st.items() if isinstance(v, (int, float, str))}))
                         + "\n")
                fc.flush()
        for arm in ("meet", "bridge"):
            tr = Trace()
            st = Counter()
            c0, w0 = time.process_time(), time.perf_counter()
            prog = traced_construct(p, arm, a.seconds, a.seed, trace=tr, stats=st, bridge=2)
            cpu, wall = time.process_time() - c0, time.perf_counter() - w0
            ok = prog is not None
            if ok:
                try:
                    check_program(p, prog)
                except Exception:  # noqa: BLE001
                    ok = False
            fs = final.get("start") or (len(prog) if ok else 10 ** 9)
            rep = replay(p, tr, arm, fs, cpu_cap=a.cpu_cap)
            mo = Counter(m["outcome"] for m in tr.m)
            ft.write(json.dumps(dict(
                id=pid, arm=arm, len=len(prog) if ok else None, valid=ok, v18=v18len, start_final=fs,
                cpu=round(cpu, 3), wall=round(wall, 3),
                stats={k: v for k, v in st.items() if isinstance(v, (int, float, str))},
                trace=dict(fwd=len(tr.f), rev=len(tr.r), meets=len(tr.m), truncated=dict(tr.truncated),
                           meet_outcomes=dict(mo), bridge=dict(Counter(b[0] for b in tr.b))),
                replay=rep["counts"], wins=rep["wins"], sample_rows=rep["rows"][:20])) + "\n")
            ft.flush()
        print(pid, final, flush=True)


if __name__ == "__main__":
    main()
