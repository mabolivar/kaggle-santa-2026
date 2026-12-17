"""U6 integration driver: U1 families x U2 selectors on U4 exported cuts, physical replay in 48 slots.

  validate   validate + replay every exchange record and rebuild every cut from v18
  run        timed arm + matched control per cut, one JSON row per cut (append, resumable)
  summarize  funnel, CPU per cut and per ID, worst counterexample

  taskset -c 0-2 env PYTHONPATH=src python scripts/pulse_integrate.py validate
  flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python scripts/pulse_integrate.py run \
      --ids scored_0021 ... --out submissions/pulse_integrate/main.jsonl
  PYTHONPATH=src python scripts/pulse_integrate.py summarize submissions/pulse_integrate/main.jsonl
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pulse_integrate as pi  # noqa: E402
from santa.io import load_puzzles, load_submission  # noqa: E402
from santa.pulse_dag import DagState  # noqa: E402
from santa.verify import check_program  # noqa: E402

MANIFEST = "/home/user/wt/manifest.json"
EX = "/home/user/wt/exchange"


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def load(args):
    man = json.load(open(MANIFEST))
    pairs = pi.load_exchange(args.cuts, args.meta)
    P = {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv")}
    base = load_submission(args.base)
    return man, pairs, P, base


def cmd_validate(args):
    man, pairs, P, base = load(args)
    by = collections.defaultdict(list)
    for r, m in pairs:
        by[m["puzzle"]].append((r, m))
    n = 0
    bad = []
    st_cache = {}
    for pid in sorted(by):
        check_program(P[pid], base[pid])
        st = st_cache[pid] = DagState(P[pid], base[pid])
        for r, m in by[pid]:
            try:
                pi.rebuild_cut(st, r, m)
                n += 1
            except pi.ValidationError as e:
                bad.append(str(e))
    stat = collections.Counter((m["k"], m["oracle_status"], m.get("oracle_exhausted")) for _, m in pairs)
    print(json.dumps({"records": len(pairs), "rebuilt_ok": n, "bad": bad,
                      "by_k_status_exhausted": {str(k): v for k, v in sorted(stat.items())},
                      "cuts_sha256": sha(args.cuts), "meta_sha256": sha(args.meta),
                      "v18_sha256": sha(args.base), "manifest_v18": man["v18_csv_sha256"]}, indent=1))
    return 0 if not bad else 1


def cmd_run(args):
    man, pairs, P, base = load(args)
    done = set()
    if os.path.exists(args.out):
        done = {json.loads(l)["id"] for l in open(args.out)}
    ids = args.ids or man["dev30_ids"]
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    statuses = set(args.status)
    todo = [(r, m) for r, m in pairs if m["puzzle"] in ids and m["oracle_status"] in statuses
            and r["id"] not in done and (not args.cut_ids or r["id"] in args.cut_ids)]
    if args.limit:
        todo = todo[:args.limit]
    st_cache = {}
    with open(args.out, "a") as f:
        for r, m in todo:
            pid = m["puzzle"]
            if pid not in st_cache:
                check_program(P[pid], base[pid])
                st_cache.clear()
                st_cache[pid] = DagState(P[pid], base[pid])
            st = st_cache[pid]
            t0 = time.process_time()
            cut = pi.rebuild_cut(st, r, m)
            val_cpu = time.process_time() - t0
            row = pi.run_arm(st, cut, r, m, hmax=args.hmax, node_cap=args.node_cap, K=args.K)
            row["validate_cpu"] = round(val_cpu, 4)
            if not args.no_control:
                budget = row["arm_cpu"] if args.control_seconds is None else args.control_seconds
                row["control"] = pi.run_control(st, cut, max(budget, 1e-3))
            row["maxrss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
            f.flush()
            print(r["id"], m["oracle_status"], "gen", row["gen_cpu"], "arm", row["arm_cpu"],
                  {a: v["cost"] for a, v in row["arms"].items()}, "base", row["baseline_writes"],
                  "ctl", row.get("control", {}).get("status"), flush=True)
    return 0


# --------------------------------------------------------------------------- summary
def summarize(rows):
    out = {"cuts": len(rows)}
    arms = sorted({a for r in rows for a in r["arms"]})
    out["by_status"] = dict(collections.Counter(r["oracle_status"] for r in rows))
    out["discrepancies"] = [(r["id"], r["discrepancy"]) for r in rows if r["discrepancy"]]
    out["cuts_all_goals_generated"] = sum(1 for r in rows if r["goals_with_plans"] == len(r["gen"]))
    out["cuts_any_goal_generated"] = sum(1 for r in rows if r["goals_with_plans"] > 0)
    out["goal_searches"] = sum(len(r["gen"]) for r in rows)
    out["goals_with_plans"] = sum(r["goals_with_plans"] for r in rows)
    out["goal_status"] = dict(collections.Counter(g["status"] for r in rows for g in r["gen"].values()))
    out["goal_helpers_complete"] = dict(collections.Counter(
        g["helpers_complete"] for r in rows for g in r["gen"].values()))
    fun = {}
    for a in arms:
        rs = [r["arms"][a] for r in rows if a in r["arms"]]
        fun[a] = {
            "cuts": len(rs),
            "selected_union": sum(1 for x in rs if x["cost"] is not None),
            "infeasible_restricted": sum(1 for x in rs if x["status"] == "infeasible_restricted"),
            "union_eq_baseline": sum(1 for r in rows if a in r["arms"] and r["arms"][a]["cost"] == r["baseline_writes"]),
            "below_baseline": sum(1 for x in rs if x.get("below_baseline")),
            "acyclic": sum(1 for x in rs if x.get("below_baseline") and x.get("stage") not in ("cyclic", "witness_bad")),
            "alloc_ok": sum(1 for x in rs if x.get("stage") in ("no_strict_gain", "verified_shorter", "verify_fail")),
            "verified_shorter": sum(1 for x in rs if x.get("stage") == "verified_shorter"),
            "sum_cost_selected": sum(x["cost"] for x in rs if x["cost"] is not None),
            "sel_cpu": round(sum(x["sel_cpu"] for x in rs), 4),
            "ret_cpu": round(sum(x["ret_cpu"] for x in rs) / 2, 4),
        }
    out["funnel"] = fun
    gaps = []
    for r in rows:
        for fam in ("shortest", "helper_div"):
            for b in ("", "+b"):
                g, e = r["arms"].get(f"{fam}{b}/greedy"), r["arms"].get(f"{fam}{b}/exact")
                if g and e and g["cost"] is not None and e["cost"] is not None:
                    gaps.append((g["cost"] - e["cost"], r["id"], fam + b))
    out["exact_beats_greedy"] = sum(1 for x in gaps if x[0] > 0)
    out["greedy_beats_exact"] = sum(1 for x in gaps if x[0] < 0)
    cmpf = collections.Counter()
    for r in rows:
        for b in ("", "+b"):
            s, h = r["arms"].get(f"shortest{b}/exact"), r["arms"].get(f"helper_div{b}/exact")
            if s and h and s["cost"] is not None and h["cost"] is not None:
                cmpf[(b or "gen", "helper_div<shortest" if h["cost"] < s["cost"] else
                      "helper_div>shortest" if h["cost"] > s["cost"] else "tie")] += 1
    out["family_exact_cmp"] = {f"{k[0]}:{k[1]}": v for k, v in sorted(cmpf.items())}
    # margin over baseline of the best exact union (gen + baseline) per cut
    margin = collections.Counter()
    for r in rows:
        best = [r["arms"][a]["cost"] for a in r["arms"] if a.endswith("/exact") and r["arms"][a]["cost"] is not None]
        margin[(min(best) - r["baseline_writes"]) if best else None] += 1
    out["best_union_minus_baseline"] = {str(k): v for k, v in sorted(margin.items(), key=lambda x: (x[0] is None, x[0] or 0))}
    cpu = {k: round(sum(r[k] for r in rows), 3) for k in ("gen_cpu", "arm_cpu", "arm_wall")}
    cpu["validate_cpu"] = round(sum(r.get("validate_cpu", 0) for r in rows), 3)
    cpu["arm_cpu_max"] = max((r["arm_cpu"] for r in rows), default=0)
    cpu["arm_cpu_median"] = sorted(r["arm_cpu"] for r in rows)[len(rows) // 2] if rows else 0
    out["cpu"] = cpu
    ctl = [r["control"] for r in rows if "control" in r]
    if ctl:
        out["control"] = {"n": len(ctl), "status": dict(collections.Counter(c["status"] for c in ctl)),
                          "verified_shorter": sum(c["verified_shorter"] for c in ctl),
                          "cpu": round(sum(c["cpu"] for c in ctl), 3), "wall": round(sum(c["wall"] for c in ctl), 3)}
    per_id = collections.defaultdict(lambda: [0, 0.0, 0.0, 0])
    for r in rows:
        x = per_id[r["puzzle"]]
        x[0] += 1
        x[1] += r["arm_cpu"]
        x[2] += r.get("control", {}).get("cpu", 0.0)
        x[3] += any(v.get("stage") == "verified_shorter" for v in r["arms"].values())
    out["per_id"] = {k: {"cuts": v[0], "arm_cpu": round(v[1], 3), "control_cpu": round(v[2], 3),
                         "verified_shorter_cuts": v[3]} for k, v in sorted(per_id.items())}
    return out


def coverage_by_depth(rows, cuts_path):
    """Goals with a generated plan, by the helper count of the cut's own baseline plan
    (baseline plan writes - 1; other obligations count as helpers, as in U1)."""
    depth = {}
    with open(cuts_path) as fh:
        for line in fh:
            r = json.loads(line)
            for p in r["plans"]:
                depth[(r["id"], p["goal"])] = len(p["steps"]) - 1
    tab = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        for g, v in r["gen"].items():
            d = depth[(r["id"], int(g))]
            tab[d][0] += 1
            tab[d][1] += v["plans"] > 0
    return {str(d): {"goals": a, "with_plans": b} for d, (a, b) in sorted(tab.items())}


def cmd_summarize(args):
    rows = []
    for f in args.files:
        with open(f) as fh:
            rows += [json.loads(l) for l in fh]
    out = summarize(rows)
    out["coverage_by_baseline_helpers"] = coverage_by_depth(rows, args.cuts)
    print(json.dumps(out, indent=1))
    for f in args.files:
        print(f, sha(f), file=sys.stderr)
    return 0


def cmd_wall(args):
    """One generation call per process (for a clean ru_maxrss): hmax/cap cost wall on one goal."""
    pairs = pi.load_exchange(args.cuts, args.meta)
    rec = next(r for r, _ in pairs if r["id"] == args.cut)
    g = args.goal if args.goal is not None else max(rec["plans"], key=lambda p: len(p["steps"]))["goal"]
    t = time.process_time()
    res = pi.generate(rec["S"], [g], rec["limit"], args.hmax, args.node_cap)[g]
    row = {"cut": args.cut, "goal": g, "S": len(rec["S"]), "hmax": args.hmax, "node_cap": args.node_cap,
           "status": res["status"], "nodes": res["nodes"], "visited": res["visited"],
           "layer_sizes": res["layer_sizes"], "helpers_complete": res["helpers_complete"],
           "plans": sorted(sorted(p) for p in res["plans"]), "cpu": round(time.process_time() - t, 3),
           "maxrss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}
    with open(args.out, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps({k: v for k, v in row.items() if k != "plans"} | {"n_plans": len(row["plans"])}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "run"):
        p = sub.add_parser(name)
        p.add_argument("--cuts", default=f"{EX}/u4_cuts_v1.jsonl")
        p.add_argument("--meta", default=f"{EX}/u4_cuts_meta.jsonl")
        p.add_argument("--base", default=str(ROOT / "submissions/v18.csv"))
        if name == "run":
            p.add_argument("--ids", nargs="*")
            p.add_argument("--cut-ids", nargs="*")
            p.add_argument("--status", nargs="*", default=["unknown", "infeasible"])
            p.add_argument("--hmax", type=int, default=2)
            p.add_argument("--node-cap", type=int, default=128)
            p.add_argument("--K", type=int, default=16)
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--control-seconds", type=float, default=None)
            p.add_argument("--no-control", action="store_true")
            p.add_argument("--out", required=True)
    p = sub.add_parser("wall")
    p.add_argument("--cuts", default=f"{EX}/u4_cuts_v1.jsonl")
    p.add_argument("--meta", default=f"{EX}/u4_cuts_meta.jsonl")
    p.add_argument("--cut", required=True)
    p.add_argument("--goal", type=int)
    p.add_argument("--hmax", type=int, required=True)
    p.add_argument("--node-cap", type=int, required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("summarize")
    p.add_argument("files", nargs="+")
    p.add_argument("--cuts", default=f"{EX}/u4_cuts_v1.jsonl")
    args = ap.parse_args(argv)
    return {"validate": cmd_validate, "run": cmd_run, "summarize": cmd_summarize,
            "wall": cmd_wall}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
