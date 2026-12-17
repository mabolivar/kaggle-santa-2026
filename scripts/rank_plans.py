#!/usr/bin/env python3
"""R3 exact window / plan teacher.

  python3 scripts/rank_plans.py smoke                       # seconds: tiny puzzle, all invariants checked
  python3 scripts/rank_plans.py pilot --manifest M --states S --out submissions/rank_plans \
        [--ids a,b] [--positions 0,1,2,3] [--max-forks 4] [--cpu-chunk 840] [--cpu-total 1800]
        # manifest-driven; resumes and appends (skips state hashes already in summaries.jsonl)
  python3 scripts/rank_plans.py analyze --out submissions/rank_plans [--report docs/plans/rank_plans-data/analysis.json]
  python3 scripts/rank_plans.py publish --out submissions/rank_plans --exchange /home/user/wt2/exchange

Timed runs: flock /home/user/wt2/bench2.lock taskset -c 2 <cmd>   (env: OMP/NUMBA/OPENBLAS threads = 1).
All CPU (anchor build, window construction, free + forced solves, fork continuations, squeeze/verify) is counted.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_manifest as rm  # noqa: E402
from santa import rank_plans as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

CONT = "anchor_nalt1"          # continuation after the forced first plan (split_beam anchor, K=128)
WCONT = "window3_pin_first"    # window-level teacher label (fixed lists, pinned first target)


def cpu() -> float:
    return time.process_time()


def read_jsonl(path):
    p = Path(path)
    return [json.loads(l) for l in open(p) if l.strip()] if p.exists() else []


def capture(puzzle_id, want, store):
    def hook(dec):
        if dec.index in want:
            store[dec.index] = {
                "pool": copy.deepcopy(dec.pool), "rem": set(dec.rem), "index": dec.index,
                "state": rm.state_hash(dec.pool, dec.rem),
                "dec": SimpleNamespace(prices=list(dec.prices), t=dec.t, steps=dec.steps, c=dec.c,
                                       params=dict(dec.params, nalt=8, mode="exact", window=3))}
        return None
    return hook


def label_state(puzzle, snap, anchor_len, meta, max_forks, node_cap=rp.NODE_CAP, nalt_override=None):
    """Everything for one state. Returns (summary dict, rows)."""
    t0 = cpu()
    pool = copy.deepcopy(snap["pool"])
    dec = snap["dec"]
    c0 = cpu()
    order, lists, fx = rp.window_for(puzzle, pool, dec)
    cpu_window = cpu() - c0
    t = dec.t
    cands = lists[t]
    base = rp.plan_index(lists, t, 0)
    n = len(cands)
    summ = {"puzzle": puzzle.id, "split": meta["split"], "family": puzzle.family, "state": snap["state"],
            "decision": snap["index"], "t": t, "order": order, "n_cands": n,
            "list_sizes": {str(g): len(lists[g]) for g in sorted(lists)},
            "immediate": [len(N) for _, N in cands],
            "helpers": [sum(1 for s in N if s[0] not in set(puzzle.targets)) for _, N in cands],
            "cpu_window_s": cpu_window, "anchor": anchor_len}
    if n == 1:
        summ.update(status="single_candidate", cpu_s=cpu() - t0)
        return summ, []
    defs = [rp.defs_of(N) for _, N in cands]
    dd = SimpleNamespace(t=t, c=dec.c, rem=snap["rem"])
    phi = rp.features_of(puzzle, pool, dd, order, lists)
    summ["phi"] = phi
    chash_all = rm.candidates_hash(defs)
    free = rp.solve_fixture(fx, order, node_cap)
    forced = [rp.pinned_solve(fx, order, t, base + i, node_cap) for i in range(n)]
    u7_idx = None
    if free["chosen"]:
        u7_idx = free["chosen"][t] - base
        # build_options merges identical value sets keeping the first; U7's choice index refers to that plan
    summ["free"] = {k: free[k] for k in ("status", "cost", "lb", "nodes", "cpu_s", "greedy")}
    summ["u7_idx"] = u7_idx
    summ["forced"] = [{k: f[k] for k in ("status", "cost", "lb", "nodes", "cpu_s", "greedy")} for f in forced]
    summ["cpu_forced_s"] = sum(f["cpu_s"] for f in forced)
    costs = [f["cost"] for f in forced]
    # fork selection: anchor (slot 0, free from the anchor trajectory), U7's pick, fewest immediate writes,
    # then by (forced cost, slot).  Candidates with identical new definitions would be one fork (none occur).
    imm = [len(N) for _, N in cands]
    pri = [0, u7_idx, min(range(n), key=lambda i: (imm[i], i))] + sorted(range(n), key=lambda i: (costs[i], i))
    chosen = []
    for i in pri:
        if i is not None and i not in chosen:
            chosen.append(i)
        if len(chosen) >= max_forks:
            break
    forks = {}
    cpu_forks = 0.0
    for i in chosen:
        if i == 0:
            forks[i] = dict(anchor_len, cpu_s=0.0, shared_with_anchor=True)
            continue
        out, c = rp.fork_lengths(puzzle, snap, cands[i][1])
        cpu_forks += c
        forks[i] = dict(out, cpu_s=c)
    summ["forks"] = {str(i): v for i, v in forks.items()}
    summ["cpu_forks_s"] = cpu_forks
    summ["status"] = "ok"
    summ["cpu_s"] = cpu() - t0

    rows = []
    common = dict(manifest=meta["manifest"], puzzle=puzzle.id, split=meta["split"], policy="u7",
                  iteration=snap["index"], state=snap["state"], task="plan", candidates=chash_all, teacher="R3",
                  seed=0)
    for i in range(n):
        f = forced[i]
        wit = None if f["witness"] is None else rm.chash(f["witness"])
        st = {"optimal": "optimal", "bounded": "bounded"}.get(f["status"], "unknown")
        lb = f["cost"] if st == "optimal" else (f["lb"] if st == "bounded" else None)
        rows.append(rm.make_row(
            **common, action=rm.chash(defs[i]), witness=wit, features=phi[i], base=float(i),
            scope="fixed_lists", units="window_writes", lb=lb, ub=f["cost"], status=st, continuation=WCONT,
            cpu_s=round(f["cpu_s"], 4), verified=f["witness"] is not None))
    for i, fk in forks.items():
        for units, key in (("physical_len", "physical"), ("virtual_len", "virtual")):
            val = fk[key]
            rows.append(rm.make_row(
                **common, action=rm.chash(defs[i]), witness=None, features=phi[i], base=float(i),
                scope="rollout", units=units, lb=None, ub=val, status="observed" if val is not None else "invalid",
                continuation=CONT, cpu_s=round(fk["cpu_s"], 4), verified=fk["physical"] is not None))
    return summ, rows


def pilot(args):
    m = json.loads(Path(args.manifest).read_text())
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    states = {r["puzzle"]: r for r in read_jsonl(args.states)}
    train = set(m["splits"]["pilot_train"])
    ids = args.ids.split(",") if args.ids else m["splits"]["pilot_train"]
    for pid in ids:
        if pid not in train:
            raise SystemExit(f"{pid} is not a pilot TRAIN puzzle (R3 labels training puzzles only)")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sfile, rfile = out / "summaries.jsonl", out / "rows.jsonl"
    done = {r["state"] for r in read_jsonl(sfile)}
    spent_prev = sum(r.get("cpu_s", 0.0) for r in read_jsonl(sfile)) + \
        sum(r["cpu_build_s"] for r in read_jsonl(out / "builds.jsonl"))
    positions = [int(x) for x in args.positions.split(",")]
    t_start = cpu()
    print(f"CPU already spent {spent_prev:.1f}s of {args.cpu_total}s", flush=True)
    for pid in ids:
        if pid not in states:
            print("no state record yet for", pid, flush=True)
            continue
        rec = states[pid]
        want = [(k, rec["indices"][k], rec["states"][k]) for k in positions if k < len(rec["indices"])]
        todo = [w for w in want if w[2] not in done]
        if not todo:
            continue
        if spent_prev + (cpu() - t_start) >= args.cpu_total or cpu() - t_start >= args.cpu_chunk:
            print("cap reached before", pid, flush=True)
            break
        p = prac[pid]
        store = {}
        c0 = cpu()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=capture(pid, {w[1] for w in todo}, store))
        build = cpu() - c0
        c1 = cpu()
        anchor_len = rp.lengths(p, pool)
        build += cpu() - c1
        with open(out / "builds.jsonl", "a") as fh:
            fh.write(json.dumps({"puzzle": pid, "cpu_build_s": round(build, 3), "anchor": anchor_len}) + "\n")
        meta = {"split": "train", "manifest": m["manifest_hash"]}
        for k, d, sh in todo:
            if spent_prev + (cpu() - t_start) >= args.cpu_total or cpu() - t_start >= args.cpu_chunk:
                print("cap reached inside", pid, flush=True)
                break
            snap = store[d]
            assert snap["state"] == sh, f"state hash mismatch {pid} d={d}"
            summ, rows = label_state(p, snap, anchor_len, meta, args.max_forks)
            if k == todo[0][0]:
                summ["cpu_anchor_build_s"] = round(build, 3)   # charged once per (puzzle, chunk)
            summ["cpu_s"] = summ["cpu_s"] + (build if k == todo[0][0] else 0.0)
            with open(sfile, "a") as fh:
                fh.write(json.dumps(summ) + "\n")
            with open(rfile, "a") as fh:
                for r in rows:
                    fh.write(json.dumps(r) + "\n")
            print(pid, d, summ["status"], summ.get("n_cands"), f"cpu={summ['cpu_s']:.1f}", flush=True)
        # (break out of the puzzle loop only via the outer checks)
    spent = sum(r.get("cpu_s", 0.0) for r in read_jsonl(sfile))
    print(f"total CPU spent (summaries incl. builds charged to first state): {spent:.1f}s", flush=True)


# ----------------------------------------------------------------------------------------------- analysis
def boot(vals_by_puzzle, B=4000, seed=0):
    """Paired bootstrap over puzzles of the mean of per-puzzle values."""
    rnd = random.Random(seed)
    keys = sorted(vals_by_puzzle)
    if not keys:
        return None
    ms = []
    for _ in range(B):
        s = [vals_by_puzzle[rnd.choice(keys)] for _ in keys]
        ms.append(sum(s) / len(s))
    ms.sort()
    return [ms[int(0.025 * B)], ms[int(0.975 * B)]]


def analyze(args):
    out = Path(args.out)
    S = [s for s in read_jsonl(out / "summaries.jsonl")]
    allst = len(S)
    dec = [s for s in S if s["status"] == "ok"]
    single = [s for s in S if s["status"] == "single_candidate"]
    res = {"states_total": allst, "single_candidate_states": len(single), "multi_candidate_states": len(dec),
           "puzzles": sorted({s["puzzle"] for s in S})}
    # coverage / proof capability
    stat = {"optimal": 0, "bounded": 0, "unknown": 0}
    for s in dec:
        for f in s["forced"]:
            stat[f["status"] if f["status"] in stat else "unknown"] += 1
    res["forced_status_counts"] = stat
    res["free_status_counts"] = {k: sum(1 for s in dec if s["free"]["status"] == k) for k in ("optimal", "bounded")}
    res["cpu"] = {"window_s": sum(s["cpu_window_s"] for s in S), "free_u7_direct_s": sum(s["free"]["cpu_s"] for s in dec),
                  "forced_total_s": sum(s["cpu_forced_s"] for s in dec),
                  "forks_s": sum(s["cpu_forks_s"] for s in dec), "all_s": sum(s["cpu_s"] for s in S)}
    res["max_nodes_forced"] = max([f["nodes"] for s in dec for f in s["forced"]] or [0])
    # per-state comparisons on the forked subset
    per_state = []
    for s in dec:
        forks = {int(k): v for k, v in s["forks"].items()}
        costs = [f["cost"] for f in s["forced"]]
        ok_exact = all(f["status"] == "optimal" for f in s["forced"])
        phys = {i: v["physical"] for i, v in forks.items()}
        valid = {i: v for i, v in phys.items() if v is not None}
        if 0 not in valid:
            continue
        a = valid[0]
        u7 = s["u7_idx"]
        imm = s["immediate"]
        fmin = min(costs)
        arg_f = min(range(s["n_cands"]), key=lambda i: (costs[i], i))      # exact joint, ties -> lowest slot
        arg_i = min(range(s["n_cands"]), key=lambda i: (imm[i], i))         # immediate writes, ties -> slot
        cand_tie = sorted(i for i in range(s["n_cands"]) if costs[i] == fmin)
        rec = {"puzzle": s["puzzle"], "state": s["state"], "decision": s["decision"], "n": s["n_cands"],
               "exact": ok_exact, "tie_min": len(cand_tie) > 1, "forced_min_slots": cand_tie,
               "u7_idx": u7, "forced_cost_min": fmin, "forced_anchor": costs[0],
               "distinct_forced_costs": len(set(costs)), "anchor_phys": a, "forks": len(valid),
               "free_equals_min_forced": (s["free"]["cost"] == fmin) if ok_exact and s["free"]["status"] == "optimal" else None}
        rec["u7_changes_action"] = u7 != 0
        rec["u7_phys"] = valid.get(u7)
        rec["u7_virt"] = forks[u7]["virtual"] if u7 in forks else None
        rec["anchor_virt"] = forks[0]["virtual"]
        rec["forced_argmin_idx"] = arg_f
        rec["forced_argmin_phys"] = valid.get(arg_f)
        rec["forced_argmin_virt"] = forks[arg_f]["virtual"] if arg_f in forks else None
        rec["immediate_argmin_phys"] = valid.get(arg_i)
        rec["immediate_argmin_idx"] = arg_i
        rec["best_forked_phys"] = min(valid.values())
        rec["best_forked_idx"] = min(valid, key=lambda i: (valid[i], i))
        rec["best_forked_virt_min"] = min(v["virtual"] for v in forks.values())
        # local-vs-completed pair reversals within the forked set
        idx = sorted(valid)
        rev = pairs = 0
        for x in range(len(idx)):
            for y in range(x + 1, len(idx)):
                i, j = idx[x], idx[y]
                if costs[i] != costs[j] and valid[i] != valid[j]:
                    pairs += 1
                    rev += (costs[i] < costs[j]) != (valid[i] < valid[j])
        rec["pairs"], rec["reversals"] = pairs, rev
        # regret of the forced-cost rule among forked candidates (only when its pick was forked)
        per_state.append(rec)
    res["forked_states"] = len(per_state)
    res["states_with_forced_cost_spread"] = sum(1 for r in per_state if r["distinct_forced_costs"] > 1)
    res["states_forced_min_tied"] = sum(1 for r in per_state if r["tie_min"])
    res["free_equals_min_forced_checked"] = sum(1 for r in per_state if r["free_equals_min_forced"] is not None)
    res["free_equals_min_forced_fail"] = sum(1 for r in per_state if r["free_equals_min_forced"] is False)
    res["pair_reversals"] = {"pairs": sum(r["pairs"] for r in per_state), "reversals": sum(r["reversals"] for r in per_state)}

    def paired(key_a, key_b, name):
        """Per-state delta = phys(key_a) - phys(key_b) (negative = key_a shorter); per-puzzle means."""
        by = {}
        wtl = [0, 0, 0]
        for r in per_state:
            va, vb = r.get(key_a), r.get(key_b)
            if va is None or vb is None:
                continue
            d = va - vb
            by.setdefault(r["puzzle"], []).append(d)
            wtl[0 if d < 0 else 1 if d == 0 else 2] += 1
        pm = {k: sum(v) / len(v) for k, v in by.items()}
        ps = {k: sum(v) for k, v in by.items()}
        tot = sum(ps.values())
        big = min(ps, key=ps.get) if ps else None
        worst = max(ps, key=ps.get) if ps else None
        drop = (tot - ps[big]) if big else None
        return {"name": name, "n_states": sum(wtl), "states_W_T_L_(a_shorter,tie,a_longer)": wtl,
                "sum_delta_states": tot, "per_puzzle_sum": ps, "puzzles": len(ps),
                "puzzle_W_T_L": [sum(1 for v in ps.values() if v < 0), sum(1 for v in ps.values() if v == 0),
                                 sum(1 for v in ps.values() if v > 0)],
                "mean_per_puzzle_delta": (sum(pm.values()) / len(pm)) if pm else None,
                "boot95_mean_per_puzzle": boot(pm), "largest_win_puzzle": (big, ps.get(big)),
                "largest_loss_puzzle": (worst, ps.get(worst)), "sum_dropping_largest_win": drop}

    res["cmp"] = [
        paired("u7_phys", "anchor_phys", "U7 pick (fork) vs anchor, physical (a=U7)"),
        paired("forced_argmin_phys", "anchor_phys", "forced-cost argmin vs anchor, physical"),
        paired("immediate_argmin_phys", "anchor_phys", "immediate-writes argmin vs anchor, physical"),
        paired("best_forked_phys", "anchor_phys", "best forked (hindsight, upper estimate) vs anchor, physical"),
        paired("best_forked_phys", "u7_phys", "best forked (hindsight) vs U7 pick: value beyond direct U7"),
        paired("forced_argmin_phys", "u7_phys", "forced-cost argmin vs U7 pick, physical"),
        paired("u7_virt", "anchor_virt", "U7 pick vs anchor, virtual (arithmetic)"),
        paired("forced_argmin_virt", "anchor_virt", "forced-cost argmin vs anchor, virtual"),
    ]
    # actionable puzzles: best forked strictly shorter than anchor
    act = {}
    for r in per_state:
        if r["best_forked_phys"] < r["anchor_phys"]:
            act.setdefault(r["puzzle"], []).append(r["anchor_phys"] - r["best_forked_phys"])
    res["actionable_puzzles_hindsight"] = {k: sum(v) for k, v in act.items()}
    res["per_state"] = per_state
    dst = Path(args.report) if args.report else out / "analysis.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "per_state"}, indent=1))


def backfill(args):
    """Compute phi for every labelled state through the ONLINE function rank_plans.candidates (so offline rows
    and online features are the same code), append to phi.jsonl.  CPU is charged separately (not labeling)."""
    out = Path(args.out)
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    have = {r["state"] for r in read_jsonl(out / "phi.jsonl")}
    S = [s for s in read_jsonl(out / "summaries.jsonl") if s["status"] == "ok" and s["state"] not in have]
    t0 = cpu()
    for pid in sorted({s["puzzle"] for s in S}):
        want = {s["decision"]: s["state"] for s in S if s["puzzle"] == pid}
        got = {}

        def hook(dec):
            if dec.index in want:
                acts, phi, base = rp.candidates(dec)
                got[dec.index] = (rm.state_hash(dec.pool, dec.rem), phi, base, [rm.chash(a["defs"]) for a in acts])
            return None
        rm.run_loop(prac[pid], K=128, nalt=1, hook=hook)
        with open(out / "phi.jsonl", "a") as fh:
            for d, (sh, phi, base, ac) in got.items():
                assert sh == want[d], (pid, d)
                fh.write(json.dumps({"state": sh, "phi": phi, "base": base, "actions": ac}) + "\n")
    print(f"backfill cpu {cpu() - t0:.1f}s", flush=True)


def publish(args):
    src = Path(args.out) / "rows.jsonl"
    rows = rm.read_rows(src)           # validates every row
    phis = {r["state"]: r for r in read_jsonl(Path(args.out) / "phi.jsonl")}
    for r in rows:
        ph = phis[r["state"]]
        slot = ph["actions"].index(r["action"])          # action hash identifies the slot
        r["features"], r["base"] = ph["phi"][slot], ph["base"][slot]
        r["iteration"] = 0            # DAgger round 0 (no aggregation); decision index lives in the state/summaries
    src2 = Path(args.out) / "rows_v1.jsonl"
    src2.write_text("".join(json.dumps(r) + "\n" for r in rows))
    src = src2
    rows = rm.read_rows(src)
    ex = Path(args.exchange)
    dst = ex / "rank_plans_rows_v1.jsonl"
    tmp = ex / "rank_plans_rows_v1.jsonl.tmp"
    tmp.write_bytes(src.read_bytes())
    os.replace(tmp, dst)
    h = hashlib.sha256(dst.read_bytes()).hexdigest()
    (ex / "rank_plans_rows_v1.jsonl.sha256").write_text(f"{h}  rank_plans_rows_v1.jsonl\n")
    print(len(rows), "rows", h)


def smoke(_):
    from santa import pulse_union as pu
    prac = load_puzzles(ROOT / "data/practice_puzzles.csv")
    p = next(x for x in prac if x.family == "shared")
    store = {}
    pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=capture(p.id, {0, 2}, store))
    anchor = rp.lengths(p, pool)
    for d, snap in sorted(store.items()):
        summ, rows = label_state(p, snap, anchor, {"split": "train", "manifest": "smoke"}, 3)
        print(d, summ["status"], summ.get("n_cands"), summ.get("immediate"),
              [f["cost"] for f in summ.get("forced", [])], summ.get("free", {}).get("cost"),
              {k: (v["physical"], v["virtual"]) for k, v in summ.get("forks", {}).items()})
        if summ["status"] == "ok":
            fm = min(f["cost"] for f in summ["forced"])
            assert fm == summ["free"]["cost"], "min forced != free optimum"
            assert summ["forks"]["0"]["physical"] == anchor["physical"]
    print("smoke ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("smoke"); s.set_defaults(f=smoke)
    s = sub.add_parser("pilot")
    s.add_argument("--manifest", required=True); s.add_argument("--states", required=True)
    s.add_argument("--out", required=True); s.add_argument("--ids", default="")
    s.add_argument("--positions", default="0,1,2,3"); s.add_argument("--max-forks", type=int, default=4)
    s.add_argument("--cpu-chunk", type=float, default=840.0); s.add_argument("--cpu-total", type=float, default=1800.0)
    s.set_defaults(f=pilot)
    s = sub.add_parser("analyze"); s.add_argument("--out", required=True); s.add_argument("--report", default="")
    s.set_defaults(f=analyze)
    s = sub.add_parser("backfill"); s.add_argument("--out", required=True); s.set_defaults(f=backfill)
    s = sub.add_parser("publish"); s.add_argument("--out", required=True); s.add_argument("--exchange", required=True)
    s.set_defaults(f=publish)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
