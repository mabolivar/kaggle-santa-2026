"""U4 (parallel plan) driver: overlapping shared-boundary repairs vs private-cone control.

Subcommands (all opt-in, read-only on submissions/v18.csv):

  export  fixture v1 cuts + sidecar meta (deterministic subset per ID), optional oracle status
  screen  equal-CPU arms per ID (run under the bench lock, taskset -c 3)
  diag    untimed funnel over every eligible cut (node-capped oracle, diagnostic only)

  PYTHONPATH=src python scripts/pulse_overlap.py export --out-dir /home/user/wt/exchange
  flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python scripts/pulse_overlap.py \
      screen --arms control_k1 control_k2 overlap_k2 --seconds 2 --out submissions/pulse_overlap/screen.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pulse_dag, pulse_overlap as po  # noqa: E402
from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.pulse_types import Limits, json_safe  # noqa: E402
from santa.verify import check_program  # noqa: E402

MANIFEST = "/home/user/wt/manifest.json"


def load(args):
    man = json.load(open(MANIFEST))
    ids = args.ids or man["dev30_ids"]
    P = {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv")}
    base = load_submission(args.base)
    for i in ids:
        check_program(P[i], base[i])
    return man, ids, P, base


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# --------------------------------------------------------------------------- export
def select_cuts(st, ov, cap, per_k):
    """Deterministic subset: valid cuts that differ from the private-cone control, 1 <= k <= 2,
    2 <= |D| <= 4, ordered by (k, |N|, values); per_k of each k."""
    pool = {1: [], 2: []}
    funnel = po.new_funnel()
    for N, meta in po.generate(st, ov, cap=cap, funnel=funnel):
        k, Dm = ov.k_of(N)
        nd = bin(Dm).count("1")
        if k in pool and 2 <= nd <= 4:
            pool[k].append((bin(N).count("1"), ov.vals(N), N, meta))
    out = []
    for k in (1, 2):
        pool[k].sort(key=lambda x: (x[0], x[1]))
        got = 0
        for _, _, N, meta in pool[k]:
            if got >= per_k:
                break
            c = po.describe(st, po.make_cut(ov, N, meta), cap)
            if c.reason or not c.differs:
                continue
            out.append(c)
            got += 1
    return out, funnel


def cmd_export(args):
    man, ids, P, base = load(args)
    os.makedirs(args.out_dir, exist_ok=True)
    recs, metas = [], []
    for pid in ids:
        pz = P[pid]
        st = DagState(pz, base[pid])
        ov = po.Overlap(st)
        cuts, funnel = select_cuts(st, ov, args.cap, args.per_k)
        extra = {}
        for n, c in enumerate(cuts):
            cid = f"{pid}/u4c{n:05d}"
            if args.oracle_seconds > 0:
                from santa.helper_pulse import decide
                from santa.pulse_types import Query
                t0 = time.process_time()
                d = decide(Query(c.S, c.D, c.D, pz.value_limit), c.k,
                           Limits.seconds(args.oracle_seconds))
                extra[cid] = {"oracle_status": d.status, "oracle_k": c.k,
                              "oracle_helper_lb": d.helper_lb, "oracle_exhausted": d.exhausted,
                              "oracle_cpu": round(time.process_time() - t0, 4),
                              "oracle_scope": f"relaxed, pool S, k <= {c.k}, cap {args.oracle_seconds}s"}
            else:
                extra[cid] = {"oracle_status": "not_run"}
        for rec, meta in po.fixture_records(pz, st, cuts, 0, extra):
            po.validate_record(rec)
            recs.append(rec)
            metas.append(meta)
        print(pid, len(cuts), flush=True)
    fx = os.path.join(args.out_dir, "u4_cuts_v1.jsonl")
    mt = os.path.join(args.out_dir, "u4_cuts_meta.jsonl")
    po.write_jsonl_atomic(mt, metas)        # sidecar first, then the fixture it describes
    po.write_jsonl_atomic(fx, recs)
    print(json.dumps({"records": len(recs), "fixture": fx, "sha256": sha(fx), "meta": mt,
                      "meta_sha256": sha(mt), "base": args.base}))


# --------------------------------------------------------------------------- screen
def arm_control(kmax):
    def run(pz, prog, seconds, seed, stats):
        return pulse_dag.improve(pz, prog, time_limit=seconds, seed=seed, kmax=kmax, stats=stats)
    return run


def arm_overlap(kmax, only_differs=False):
    def run(pz, prog, seconds, seed, stats):
        f = po.new_funnel()
        try:
            return po.improve(pz, prog, seconds, kmax=kmax, only_differs=only_differs, funnel=f)
        finally:
            stats.update(json_safe(f))
    return run


ARMS = {"control_k1": arm_control(1), "control_k2": arm_control(2),
        "overlap_k1": arm_overlap(1), "overlap_k2": arm_overlap(2),
        "overlap_k2_differs": arm_overlap(2, True)}


def cmd_screen(args):
    man, ids, P, base = load(args)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        for arm in args.arms:
            for pid in ids:
                pz, prog = P[pid], base[pid]
                stats = {}
                c0, w0 = time.process_time(), time.monotonic()
                err = None
                try:
                    out = ARMS[arm](pz, prog, args.seconds, args.seed, stats)
                    check_program(pz, out)
                except Exception as e:  # noqa: BLE001  fallback: keep the incumbent
                    err = repr(e)
                    out = prog
                cpu, wall = time.process_time() - c0, time.monotonic() - w0
                row = {"arm": arm, "id": pid, "base_len": len(prog), "len": len(out),
                       "valid": err is None, "error": err, "cpu": round(cpu, 4),
                       "wall": round(wall, 4), "overrun": cpu > args.seconds * 1.05,
                       "seconds": args.seconds, "seed": args.seed, "stats": json_safe(stats),
                       "program": [list(x) for x in out] if len(out) < len(prog) else None}
                f.write(json.dumps(row) + "\n")
                f.flush()
                print(arm, pid, len(prog), len(out), round(cpu, 2), round(wall, 2), flush=True)
    print(json.dumps({"out": args.out, "sha256": sha(args.out)}))


# --------------------------------------------------------------------------- diag
def cmd_diag(args):
    """Untimed: every eligible cut (k <= kmax), node/time-capped oracle; no score claim."""
    man, ids, P, base = load(args)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        for pid in ids:
            pz = P[pid]
            st = DagState(pz, base[pid])
            ov = po.Overlap(st)
            funnel = po.new_funnel()
            events = []
            c0 = time.process_time()
            queue = []
            for N, meta in po.generate(st, ov, cap=args.cap, funnel=funnel):
                k, _ = ov.k_of(N)
                if k < 0:
                    funnel["k_negative"] += 1
                    continue
                funnel["by_k"][k] += 1
                if k > args.kmax:
                    funnel["k_excluded"] += 1
                    continue
                queue.append((k, bin(N).count("1"), N, meta))
            queue.sort(key=lambda x: x[:3])
            gen_cpu = time.process_time() - c0
            stop = None
            for k, _, N, meta in queue:
                if time.process_time() - c0 > args.id_seconds:
                    stop = "id_cap"
                    break
                c = po.describe(st, po.make_cut(ov, N, meta), args.cap)
                if c.reason:
                    funnel["invalid"] += 1
                    funnel["excluded_reasons"][c.reason] += 1
                    continue
                funnel["k_eligible"] += 1
                funnel["differs_from_control"] += int(c.differs)
                lim = Limits(deadline=time.monotonic() + args.k2_seconds, max_nodes=args.max_nodes)
                prog = po.try_cut(st, c, lim, funnel, args.k2_seconds, args.kmax, events, args.cap)
                if prog is not None:
                    funnel["accepted"] += 1
                    funnel["saved"] += len(st.program) - len(prog)
            noop_info = {}
            from santa.virtual_registers import squeeze
            noop = squeeze(pz, st.defs, st.pos, noop_info)
            row = {"id": pid, "base_len": len(st.program), "defs": len(st.defs),
                   "noop_squeeze_len": len(noop) if noop else None,
                   "noop_exact_fit": noop_info.get("exact_fit"), "queue": len(queue),
                   "gen_cpu": round(gen_cpu, 3), "cpu": round(time.process_time() - c0, 3),
                   "stop": stop, "funnel": json_safe(funnel),
                   "events_feasible": [e for e in events if e["status"] == "feasible"],
                   "unknown_by_k": json_safe(_count(events, "unknown")),
                   "infeasible_by_k": json_safe(_count(events, "infeasible")),
                   "differs_infeasible": sum(1 for e in events
                                             if e["status"] == "infeasible" and e["differs"])}
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(pid, row["queue"], {k: v for k, v in row["funnel"].items()
                                      if k in ("k_eligible", "infeasible", "unknown", "feasible",
                                               "accepted", "differs_from_control")},
                  row["cpu"], stop, flush=True)
    print(json.dumps({"out": args.out, "sha256": sha(args.out)}))


def _count(events, status):
    out = {}
    for e in events:
        if e["status"] == status:
            out[e["k"]] = out.get(e["k"], 0) + 1
    return out


# --------------------------------------------------------------------------- summarize
def cmd_summarize(args):
    """Aggregate a screen JSONL: raw lengths, paired W/T/L vs each other arm, CPU, overruns."""
    rows = [json.loads(l) for l in open(args.out)]
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    by = {(r["arm"], r["id"]): r for r in rows}
    ids = list(dict.fromkeys(r["id"] for r in rows))
    print("| arm | valid | invalid/missing | raw len | saved vs base | IDs improved | CPU s (sum) "
          "| CPU max | wall s (sum) | overruns >5% |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        rs = [by[(a, i)] for i in ids if (a, i) in by]
        ok = [r for r in rs if r["valid"]]
        bad = [r["id"] for r in rs if not r["valid"]] + [i for i in ids if (a, i) not in by]
        print(f"| {a} | {len(ok)} | {bad or 0} | {sum(r['len'] for r in ok)} | "
              f"{sum(r['base_len'] - r['len'] for r in ok)} | "
              f"{sum(r['len'] < r['base_len'] for r in ok)} | {sum(r['cpu'] for r in rs):.1f} | "
              f"{max(r['cpu'] for r in rs):.2f} | {sum(r['wall'] for r in rs):.1f} | "
              f"{[r['id'] for r in rs if r['overrun']] or 0} |")
    print()
    print("| arm A | arm B | common valid | W/T/L (A shorter / equal / longer) |")
    print("|---|---|---|---|")
    for a in arms:
        for b in arms:
            if a >= b:
                continue
            com = [i for i in ids if by.get((a, i), {}).get("valid") and by.get((b, i), {}).get("valid")]
            w = sum(by[(a, i)]["len"] < by[(b, i)]["len"] for i in com)
            l_ = sum(by[(a, i)]["len"] > by[(b, i)]["len"] for i in com)
            print(f"| {a} | {b} | {len(com)} | {w}/{len(com) - w - l_}/{l_} |")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["export", "screen", "diag", "summarize"])
    ap.add_argument("--base", default=str(ROOT / "submissions/v18.csv"))
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--cap", type=int, default=12)
    ap.add_argument("--out-dir", default="/home/user/wt/exchange")
    ap.add_argument("--per-k", type=int, default=8)
    ap.add_argument("--oracle-seconds", type=float, default=0.0)
    ap.add_argument("--arms", nargs="*", default=["control_k1", "control_k2", "overlap_k2"])
    ap.add_argument("--seconds", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "submissions/pulse_overlap/screen.jsonl"))
    ap.add_argument("--kmax", type=int, default=2)
    ap.add_argument("--k2-seconds", type=float, default=0.5)
    ap.add_argument("--max-nodes", type=int, default=200_000)
    ap.add_argument("--id-seconds", type=float, default=30.0)
    args = ap.parse_args(argv)
    {"export": cmd_export, "screen": cmd_screen, "diag": cmd_diag,
     "summarize": cmd_summarize}[args.cmd](args)


if __name__ == "__main__":
    main()
