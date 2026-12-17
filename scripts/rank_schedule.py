"""R8 driver: pressure-aware scheduling on frozen arithmetic DAGs.

Phases (all resumable, every CPU charge goes to the ledger):
  dev30      recover DAGs from the exposed dev30 programs (U7 rows file), re-allocate, no construction (cheap)
  dev30_96   K=96 anchor builds for the non-exact dev30 anchors (cond96 baseline), charged
  fixtures   rebuild R5 stress DAGs (0135 U7, 0002/0003 anchors, non-exact pilot/stress forks), re-allocate
  report     tables -> docs/plans/rank_schedule-results.md inputs (json)
Never touches splits.reserved_untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_manifest as rm  # noqa: E402
from santa import rank_physical as rp  # noqa: E402
from santa import rank_schedule as rs  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.path_relinking import closure  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.virtual_registers import squeeze  # noqa: E402

MAN = json.loads((ROOT / "docs/plans/pilot_manifest.json").read_text())
OUT = Path(os.environ.get("RS_OUT", ROOT / "docs/plans/rank_schedule-data"))
U7ROWS = Path(MAN["local_paths"]["u7_rows_with_programs"])
R5 = ROOT / "docs/plans/rank_physical-data"
LEDGER = OUT / "ledger.jsonl"
CAP = 1800.0
DEV = set(MAN["splits"]["dev30_diagnostic"])
RESERVED = set(MAN["splits"]["reserved_untouched"])
assert not (DEV & RESERVED)


def jl(path):
    return [json.loads(l) for l in open(path) if l.strip()] if Path(path).exists() else []


def append(path, rec):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def spent():
    return sum(r["cpu_s"] for r in jl(LEDGER))


def charge(phase, pid, cpu, what=""):
    append(LEDGER, {"phase": phase, "puzzle": pid, "what": what, "cpu_s": round(cpu, 3),
                    "core": sorted(os.sched_getaffinity(0)), "t": time.time()})


def scored():
    # load the scored file, keep only ids this worker may use (dev30); reserved ids are dropped on read
    return {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv") if p.id in DEV}


def practice():
    return {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}


def evaluate(p, nd, pos, tag):
    """Fixed DAG nd: current allocator vs pressure-aware allocator. Everything re-checked with check_program."""
    starts = set(p.starting_values)
    need = closure(nd, [t for t in p.targets if t not in starts], starts, pos)
    defs_total = len(nd)
    nd = {v: nd[v] for v in need}            # reachable definitions only (a dead definition is not part of the DAG)
    h = rs.dag_hash(p, nd)
    defs = dict(nd)
    t0 = time.process_time()
    cur_info: dict = {}
    cur = squeeze(p, defs, pos, cur_info)
    c_cur = time.process_time() - t0
    info: dict = {}
    t0 = time.process_time()
    new = rs.schedule_squeeze(p, defs, pos, info, do_lb=True)
    c_new = time.process_time() - t0
    for q in (cur, new):
        if q is not None:
            check_program(p, q)
    orders = rp.realise_orders(p, nd, pos)
    peaks = {n: rp.peak_live(p, nd, o) for n, o in orders}
    return {"tag": tag, "dag": h, "closure": len(nd), "defs_total": defs_total, "exact_cur": bool(cur_info.get("exact_fit")),
            "len_cur": None if cur is None else len(cur), "rebuilds_cur": None if cur is None else rp.rebuilds(p, cur),
            "peaks_existing": peaks, "peak_existing_min": min(peaks.values()),
            "exact_new": bool(info.get("new_exact")), "len_new": None if new is None else len(new),
            "rebuilds_new": None if new is None else rp.rebuilds(p, new), "peak_new": info.get("peak_new"),
            "order_new": info.get("order_name"), "used": info.get("used"), "peak_lb": info.get("peak_lb"),
            "prog_cur": None if cur is None else rs.program_hash(cur),
            "prog_new": None if new is None else rs.program_hash(new),
            "cpu_cur_s": round(c_cur, 3), "cpu_new_s": round(c_new, 3), "valid": cur is not None and new is not None}


# ------------------------------------------------------------------------------------------------ dev30
def dev30(args):
    P = scored()
    done = {(r["puzzle"], r["arm"]) for r in jl(OUT / "dev30.jsonl")}
    keep = {"control": "anchor128", "alt-exact-K8": "u7_128", "alt-exact-K8-p96": "u7_96"}
    for line in open(U7ROWS):
        r = json.loads(line)
        if r["id"] not in DEV or r["arm"] not in keep or not r.get("prog"):
            continue
        arm = keep[r["arm"]]
        if (r["id"], arm) in done:
            continue
        p = P[r["id"]]
        prog = [tuple(i) for i in r["prog"]]
        check_program(p, prog)
        t0 = time.process_time()
        nd, pos = rs.recover_dag(p, prog)
        c_rec = time.process_time() - t0
        rec = evaluate(p, nd, pos, "dev30")
        rec.update(puzzle=r["id"], arm=arm, recorded_len=r["len"], recorded_values=r["values"],
                   recorded_exact=bool(r["exact_fit"]), recorded_sha=r["sha"][:16], v18=r["v18"],
                   recover_cpu_s=round(c_rec, 3), manifest=MAN["manifest_hash"])
        rec["reproduces_recorded"] = rec["len_cur"] == r["len"] and rec["closure"] == r["values"]
        append(OUT / "dev30.jsonl", rec)
        charge("dev30", r["id"], c_rec + rec["cpu_cur_s"] + rec["cpu_new_s"], arm)
        print(r["id"], arm, rec["closure"], rec["len_cur"], rec["len_new"], rec["peak_existing_min"],
              rec["peak_new"], rec["reproduces_recorded"], flush=True)


def dev30_rebuild(args):
    """Rebuild every non-exact dev30 DAG with the real construction (pool.pos) and compare with the lifted one."""
    P = scored()
    by = {(r["puzzle"], r["arm"]): r for r in jl(OUT / "dev30.jsonl")}
    todo = sorted(k for k, r in by.items() if k[1] in ("anchor128", "u7_128") and not r["exact_cur"])
    done = {(r["puzzle"], r["arm"]) for r in jl(OUT / "dev30_rebuild.jsonl")}
    cache = {}
    for pid, arm in todo:
        if (pid, arm) in done:
            continue
        if spent() > args.cap:
            print("cap reached", flush=True)
            return
        lifted = by[(pid, arm)]
        p = P[pid]
        c_b = 0.0
        if lifted["dag"] in cache.get(pid, {}):
            pool, c_b = cache[pid][lifted["dag"]], 0.0
        else:
            kw = dict(K=128, nalt=1) if arm == "anchor128" else dict(K=128, nalt=8, mode="exact", window=3)
            t0 = time.process_time()
            pool, _, _ = rm.run_loop(p, **kw)
            c_b = time.process_time() - t0
            cache.setdefault(pid, {})[lifted["dag"]] = pool
        rec = evaluate(p, pool.defs, pool.pos, "dev30_rebuild")
        rec.update(puzzle=pid, arm=arm, build_cpu_s=round(c_b, 3), lifted_dag=lifted["dag"],
                   same_dag=rec["dag"] == lifted["dag"], lifted_len_cur=lifted["len_cur"],
                   lifted_len_new=lifted["len_new"], recorded_len=lifted["recorded_len"],
                   reproduces_recorded=rec["len_cur"] == lifted["recorded_len"])
        append(OUT / "dev30_rebuild.jsonl", rec)
        charge("dev30_rebuild", pid, c_b + rec["cpu_cur_s"] + rec["cpu_new_s"], arm)
        print(pid, arm, rec["same_dag"], rec["len_cur"], rec["len_new"], rec["peak_new"], rec["reproduces_recorded"],
              f"build={c_b:.1f} spent={spent():.0f}", flush=True)


R3_FORKS = [("practice_0046", 3, "7f25c438fb21a747", 279), ("practice_0058", 3, "c783fab585176f2a", 241),
            ("practice_0135", 20, "b703359ea1eab416", 331), ("practice_0060", 3, "e62a0cd097ad0605", 235),
            ("practice_0060", 3, "144dc02b07a01ac6", 260), ("practice_0060", 3, "ea8cdf03fd8be87e", 249),
            ("practice_0060", 18, "940ba3683a9ee3d7", 248)]     # R3 rollout rows with physical != virtual, not in R5


def r3forks(args):
    """R3's 7 extra non-exact forks: replay rank_plans' window (nalt=8, exact, window 3), match the action hash."""
    from types import SimpleNamespace
    from santa import rank_plans as rpl
    P = practice()
    done = {(r["puzzle"], r["decision"], r["action_hash"]) for r in jl(OUT / "r3forks.jsonl")}
    snaps = {}
    for pid, d, ah, phys in R3_FORKS:
        if (pid, d, ah) in done:
            continue
        if spent() > args.cap:
            print("cap reached", flush=True)
            return
        p = P[pid]
        t0 = time.process_time()
        if (pid, d) not in snaps:
            snaps.clear()
            snaps[(pid, d)] = rm.snapshot_at(p, d, K=128)
        sn = snaps[(pid, d)]
        dec = sn["dec"]
        dec2 = SimpleNamespace(prices=list(dec.prices), t=dec.t, steps=dec.steps, c=dec.c,
                               params=dict(dec.params, nalt=8, mode="exact", window=3))
        _, lists, _ = rpl.window_for(p, sn["pool"], dec2)
        match = [i for i, (_, N) in enumerate(lists[dec.t]) if rm.chash(rpl.defs_of(N)) == ah]
        if not match:
            rec = {"puzzle": pid, "decision": d, "action_hash": ah, "matched": False}
            append(OUT / "r3forks.jsonl", rec)
            charge("r3forks", pid, time.process_time() - t0, "no match")
            print(pid, d, ah, "NO MATCH", flush=True)
            continue
        N = lists[dec.t][match[0]][1]
        pool = rm.continue_from(p, sn, forced={"defs": rpl.defs_of(N)})
        c_b = time.process_time() - t0
        rec = evaluate(p, pool.defs, pool.pos, "r3fork")
        rec.update(puzzle=pid, arm="fork:r3", decision=d, action=f"slot{match[0]}", action_hash=ah, matched=True,
                   build_cpu_s=round(c_b, 3), r3_physical=phys, reproduces_r3=rec["len_cur"] == phys)
        append(OUT / "r3forks.jsonl", rec)
        charge("r3forks", pid, c_b + rec["cpu_cur_s"] + rec["cpu_new_s"], f"{d} {ah}")
        print(pid, d, ah, rec["closure"], rec["len_cur"], rec["len_new"], rec["peak_existing_min"], rec["peak_new"],
              rec["reproduces_r3"], f"build={c_b:.1f} spent={spent():.0f}", flush=True)


def dev30_96(args):
    P = scored()
    rows = {(r["puzzle"], r["arm"]): r for r in jl(OUT / "dev30.jsonl")}
    todo = [pid for (pid, arm), r in sorted(rows.items()) if arm == "anchor128" and not r["exact_cur"]]
    done = {r["puzzle"] for r in jl(OUT / "dev30_96.jsonl")}
    for pid in todo:
        if pid in done:
            continue
        if spent() > args.cap:
            print("cap reached", flush=True)
            return
        p = P[pid]
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=96, nalt=1)
        c_b = time.process_time() - t0
        rec = evaluate(p, pool.defs, pool.pos, "dev30_k96")
        rec.update(puzzle=pid, arm="anchor96", build_cpu_s=round(c_b, 3))
        append(OUT / "dev30_96.jsonl", rec)
        charge("dev30_96", pid, c_b + rec["cpu_cur_s"] + rec["cpu_new_s"], "anchor96 build")
        print(pid, rec["closure"], rec["len_cur"], rec["len_new"], rec["cpu_cur_s"], f"build={c_b:.1f}",
              f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------ fixtures
def fixture_plan():
    """Predeclared: 0135 U7; 0002/0003 anchors; every non-exact non-anchor fork of R5 (pilot + stress)."""
    plan = [("practice_0135", "u7_128", None, None), ("practice_0002", "anchor128", None, None),
            ("practice_0003", "anchor128", None, None)]
    for f, tag in (("forks.jsonl", "pilot"), ("stress/forks.jsonl", "stress")):
        for r in jl(R5 / f):
            for name, a in r["actions"].items():
                if name != "anchor" and not a["outcome"]["exact_fit"]:
                    plan.append((r["puzzle"], f"fork:{tag}", r["decision"], name))
    return plan


def fixtures(args):
    P = practice()
    plan = fixture_plan()
    done = {(r["puzzle"], r["arm"], r.get("decision"), r.get("action")) for r in jl(OUT / "fixtures.jsonl")}
    r5 = {}
    for r in jl(R5 / "fixed.jsonl"):
        r5[r["puzzle"]] = r["arms"]
    for r in jl(R5 / "stress.jsonl"):
        r5[r["puzzle"]] = {"anchor128": r["anchor128"]}
    r5f = {}
    for f in ("forks.jsonl", "stress/forks.jsonl"):
        for r in jl(R5 / f):
            for name, a in r["actions"].items():
                r5f[(r["puzzle"], r["decision"], name)] = a["outcome"]
    snaps = {}
    for pid, arm, d, name in plan:
        key = (pid, arm, d, name)
        if key in done:
            continue
        if spent() > args.cap:
            print("cap reached", flush=True)
            return
        p = P[pid]
        t0 = time.process_time()
        if arm == "u7_128":
            pool, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3)
            ref = r5[pid]["u7_128"]
        elif arm == "anchor128":
            pool, _, _ = rm.run_loop(p, K=128, nalt=1)
            ref = r5[pid]["anchor128"]
        else:
            if (pid, d) not in snaps:
                snaps.clear()
                snaps[(pid, d)] = rm.snapshot_at(p, d, K=128)
            sn = snaps[(pid, d)]
            cands, _ = rp.candidate_actions(sn["dec"])
            forced = {n: f for n, f, _ in cands}[name]
            pool = rm.continue_from(p, sn, forced=forced, K=128, nalt=1)
            ref = r5f[(pid, d, name)]
        c_b = time.process_time() - t0
        rec = evaluate(p, pool.defs, pool.pos, "fixture")
        nd = {v: pool.defs[v] for v in closure(pool.defs, [t for t in p.targets if t not in p.starting_values],
                                                set(p.starting_values), pool.pos)}
        rec.update(puzzle=pid, arm=arm, decision=d, action=name, build_cpu_s=round(c_b, 3),
                   r5_closure=ref["closure"], r5_physical=ref["physical"], r5_prog=ref["prog"],
                   reproduces_r5=(rec["closure"] == ref["closure"] and rec["len_cur"] == ref["physical"]),
                   dag_defs_equal_closure=(len(nd) == rec["closure"]), manifest=MAN["manifest_hash"])
        append(OUT / "fixtures.jsonl", rec)
        charge("fixtures", pid, c_b + rec["cpu_cur_s"] + rec["cpu_new_s"], f"{arm} {d} {name}")
        print(pid, arm, d, name, rec["closure"], rec["len_cur"], rec["len_new"], rec["peak_existing_min"],
              rec["peak_new"], rec["reproduces_r5"], f"build={c_b:.1f} spent={spent():.0f}", flush=True)


def counterexample(args):
    """The one fixture the pressure orders do not fit: rebuild, preserve the DAG, search deeper (bounded)."""
    P = practice()
    p = P["practice_0003"]
    t0 = time.process_time()
    sn = rm.snapshot_at(p, 27, K=128)
    cands, _ = rp.candidate_actions(sn["dec"])
    forced = {n: f for n, f, _ in cands}["alt1"]
    pool = rm.continue_from(p, sn, forced=forced, K=128, nalt=1)
    c_b = time.process_time() - t0
    starts = set(p.starting_values)
    need = closure(pool.defs, [t for t in p.targets if t not in starts], starts, pool.pos)
    nd = {v: pool.defs[v] for v in need}
    out = {"puzzle": p.id, "decision": 27, "action": "alt1", "dag": rs.dag_hash(p, nd), "closure": len(nd),
           "build_cpu_s": round(c_b, 2), "starts": list(p.starting_values), "targets": list(p.targets),
           "defs": [[v, d[0], d[1], d[2]] for v, d in sorted(nd.items(), key=lambda kv: pool.pos.get(kv[0], 1 << 30))]}
    res = []
    for restarts, seed in ((200, 1), (1000, 2)):
        if spent() > args.cap:
            break
        t0 = time.process_time()
        best = rs.pressure_orders(p, nd, pool.pos, restarts=restarts, seed=seed)[0]
        c = time.process_time() - t0
        res.append({"restarts": restarts, "seed": seed, "best_peak": best[2], "order": best[0], "cpu_s": round(c, 2)})
        charge("counterexample", p.id, c, f"restarts={restarts}")
        print(res[-1], flush=True)
    charge("counterexample", p.id, c_b, "rebuild")
    out["deeper_search"] = res
    out["peak_lower_bound"] = rs.peak_lower_bound(p, nd)
    (OUT / "counterexample_practice_0003_d27_alt1.json").write_text(json.dumps(out))


def boot(d, n=10000, seed=0):
    rng = random.Random(seed)
    d = list(d)
    if not d:
        return (0, 0)
    sums = sorted(sum(rng.choice(d) for _ in d) for _ in range(n))
    return (sums[int(0.025 * n)], sums[int(0.975 * n)])


def cmp(name, base, new):
    """paired by puzzle: base, new dicts puzzle -> length. delta = new - base (negative = saving)."""
    ids = sorted(set(base) & set(new))
    d = {i: new[i] - base[i] for i in ids}
    wins = {i: v for i, v in d.items() if v < 0}
    big = min(wins, key=wins.get) if wins else None
    lost = max(d, key=d.get) if d and max(d.values()) > 0 else None
    tot = sum(d.values())
    return {"cmp": name, "n": len(ids), "base_sum": sum(base[i] for i in ids), "new_sum": sum(new[i] for i in ids),
            "delta": tot, "W": sum(1 for v in d.values() if v < 0), "T": sum(1 for v in d.values() if v == 0),
            "L": sum(1 for v in d.values() if v > 0), "drop_largest": tot - d[big] if big else tot,
            "largest_win": (big, d[big]) if big else None, "largest_loss": (lost, d[lost]) if lost else None,
            "ci95_sum": boot(d.values())}


def report(args):
    dev = jl(OUT / "dev30.jsonl")
    k96 = {r["puzzle"]: r for r in jl(OUT / "dev30_96.jsonl")}
    by = {(r["puzzle"], r["arm"]): r for r in dev}
    ids = sorted({r["puzzle"] for r in dev})
    A, U = {}, {}
    for i in ids:
        a, u = by[(i, "anchor128")], by[(i, "u7_128")]
        A[i] = {"raw": a["len_cur"], "new": a["len_new"], "exact": a["exact_cur"], "closure": a["closure"]}
        U[i] = {"raw": u["len_cur"], "new": u["len_new"], "exact": u["exact_cur"], "closure": u["closure"]}
        A[i]["c96"] = min(a["len_cur"], k96[i]["len_cur"]) if not a["exact_cur"] else a["len_cur"]
        if not u["exact_cur"]:
            r96 = by.get((i, "u7_96"))
            U[i]["c96"] = min(u["len_cur"], r96["len_cur"]) if r96 else None
        else:
            U[i]["c96"] = u["len_cur"]
    out = {"dev30": {"n": len(ids), "non_exact_anchor": sum(1 for i in ids if not A[i]["exact"]),
                     "non_exact_u7": sum(1 for i in ids if not U[i]["exact"]),
                     "new_fits_all": all(by[(i, a)]["exact_new"] for i in ids for a in ("anchor128", "u7_128")
                                         if not by[(i, a)]["exact_cur"]),
                     "zero_intervention_identical": all(by[(i, a)]["prog_cur"] == by[(i, a)]["prog_new"]
                                                        for i in ids for a in ("anchor128", "u7_128")
                                                        if by[(i, a)]["exact_cur"]),
                     "reproduces_recorded": all(r["reproduces_recorded"] for r in dev), "rows": len(dev)}}
    g = lambda D, k: {i: D[i][k] for i in ids if D[i][k] is not None}
    out["dev30"]["cmp"] = [
        cmp("anchor: new vs raw squeeze", g(A, "raw"), g(A, "new")),
        cmp("anchor: new vs cond96", g(A, "c96"), g(A, "new")),
        cmp("U7: new vs raw squeeze", g(U, "raw"), g(U, "new")),
        cmp("U7: new vs cond96", g(U, "c96"), g(U, "new")),
        cmp("U7 new vs anchor new (arm comparison)", g(A, "new"), g(U, "new")),
        cmp("U7 new vs anchor cond96 (strongest previous anchor)", g(A, "c96"), g(U, "new")),
        cmp("U7 raw vs anchor raw (arm comparison before)", g(A, "raw"), g(U, "raw")),
        cmp("U7 cond96 vs anchor cond96 (arm comparison before)", g(A, "c96"), g(U, "c96")),
    ]
    out["dev30"]["rows_nonexact"] = [
        {"puzzle": i, "arm": a, "closure": by[(i, a)]["closure"], "raw": by[(i, a)]["len_cur"],
         "rebuilds": by[(i, a)]["rebuilds_cur"], "peak_existing": by[(i, a)]["peak_existing_min"],
         "peak_new": by[(i, a)]["peak_new"], "new": by[(i, a)]["len_new"], "order": by[(i, a)]["order_new"],
         "cond96": (A if a == "anchor128" else U)[i]["c96"], "dag": by[(i, a)]["dag"]}
        for i in ids for a in ("anchor128", "u7_128") if not by[(i, a)]["exact_cur"]]
    u7p96cpu = {r["id"]: r["cpu"] for r in map(json.loads, open(U7ROWS)) if r["arm"] == "alt-exact-K8-p96"
                and r["id"] in DEV}
    out["dev30"]["cpu"] = {"scheduler_s_all_non_exact": round(sum(by[(i, a)]["cpu_new_s"] for i in ids
                                                                  for a in ("anchor128", "u7_128")
                                                                  if not by[(i, a)]["exact_cur"]), 3),
                           "cond96_anchor_builds_s": round(sum(r["build_cpu_s"] for r in k96.values()), 1),
                           "cond96_u7_builds_s": round(sum(u7p96cpu.values()), 1)}
    fx = jl(OUT / "fixtures.jsonl")
    seen, rows = {}, []
    for r in fx:
        if r["dag"] in seen:
            seen[r["dag"]]["dup"] = seen[r["dag"]].get("dup", 0) + 1
            continue
        seen[r["dag"]] = r
        rows.append(r)
    out["fixtures"] = {"n_rows": len(fx), "n_unique_dags": len(rows),
                       "reproduces_r5": all(r["reproduces_r5"] for r in fx),
                       "fits_new": sum(1 for r in rows if r["exact_new"]),
                       "rows": [{k: r[k] for k in ("puzzle", "arm", "decision", "action", "dag", "closure", "len_cur",
                                                   "rebuilds_cur", "peak_existing_min", "peak_new", "len_new",
                                                   "exact_new", "order_new", "peak_lb", "cpu_new_s")} for r in rows]}
    per = {}
    for r in rows:
        per.setdefault(r["puzzle"], []).append(r["len_new"] - r["len_cur"])
    out["fixtures"]["per_puzzle_sum_delta_vs_raw"] = {k: sum(v) for k, v in per.items()}
    raw = {}
    for r in jl(LEDGER):
        raw[r["phase"]] = raw.get(r["phase"], 0) + r["cpu_s"]
    out["ledger"] = {k: round(v, 1) for k, v in raw.items()}
    out["ledger"]["total"] = round(sum(raw.values()), 1)
    rb = jl(OUT / "dev30_rebuild.jsonl")
    out["dev30_rebuild"] = {"n": len(rb), "same_dag": sum(1 for r in rb if r["same_dag"]),
                            "new_fits": sum(1 for r in rb if r["exact_new"]),
                            "len_new_equal_lifted": sum(1 for r in rb if r["len_new"] == r["lifted_len_new"]),
                            "len_cur_equal_lifted": sum(1 for r in rb if r["len_cur"] == r["lifted_len_cur"]),
                            "reproduces_recorded": sum(1 for r in rb if r["reproduces_recorded"]),
                            "build_cpu_s": round(sum(r["build_cpu_s"] for r in rb), 1)}
    r3 = jl(OUT / "r3forks.jsonl")
    out["r3forks"] = {"n": len(r3), "matched": sum(1 for r in r3 if r["matched"]),
                      "reproduces_r3": sum(1 for r in r3 if r.get("reproduces_r3")),
                      "fits_new": sum(1 for r in r3 if r.get("exact_new")),
                      "rows": [{k: r[k] for k in ("puzzle", "decision", "dag", "closure", "len_cur", "len_new",
                                                  "peak_existing_min", "peak_new", "exact_new", "rebuilds_cur")}
                               for r in r3 if r["matched"]]}
    out["fixtures"]["prog_hash_equal_r5"] = sum(1 for r in fx if r["prog_cur"] == r["r5_prog"])
    (OUT / "summary.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["dev30", "dev30_96", "dev30_rebuild", "r3forks", "fixtures", "counterexample", "report"])
    ap.add_argument("--cap", type=float, default=CAP)
    a = ap.parse_args()
    {"dev30": dev30, "dev30_96": dev30_96, "dev30_rebuild": dev30_rebuild, "r3forks": r3forks, "fixtures": fixtures, "counterexample": counterexample, "report": report}[a.phase](a)


if __name__ == "__main__":
    main()
