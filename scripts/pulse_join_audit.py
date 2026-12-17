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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=str(ROOT / "subsets/dev30.csv"))
    ap.add_argument("--puzzles", default=str(ROOT / "data/puzzles.csv"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--cpu-cap", type=float, default=2.0)
    ap.add_argument("--skip-controls", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = [r["id"] for r in csv.DictReader(open(a.set))]
    if a.ids:
        ids = a.ids
    P = {p.id: p for p in load_puzzles(a.puzzles)}
    v18 = load_submission(ROOT / "submissions/v18.csv")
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
