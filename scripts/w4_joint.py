#!/usr/bin/env python3
"""w4_joint CLI (J): rebuild | audit | windows | splice | export | enumerate | replay. Thin wrapper over santa.w4_joint."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

WORK = Path("/home/user/wt3/w4j_work")


def ledger(entry: dict) -> None:
    entry["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(ROOT / "docs/plans/w4_joint-data/cpu_ledger.jsonl", "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def cmd_rebuild(a):
    from santa import rank_baseline as RB
    from santa.io import load_puzzles
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    (WORK / "inc").mkdir(parents=True, exist_ok=True)
    t0 = time.process_time()
    for pid in a.ids:
        out = WORK / "inc" / f"{pid}.json"
        if out.exists():
            continue
        r = RB.run_control(prac[pid], "anchor", 128)
        r["puzzle"] = pid
        out.write_text(json.dumps(r))
        print(pid, r.get("physical"), r.get("virtual"), r.get("sha", "")[:8], round(r["cpu"], 1), flush=True)
    ledger({"mode": "rebuild", "ids": a.ids, "cpu": time.process_time() - t0})


def load_incumbents():
    return {p.stem: json.loads(p.read_text()) for p in sorted((WORK / "inc").glob("*.json"))}


def c14_programs():
    from santa import w4_contract as C
    from santa.io import Puzzle
    import csv
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    ids = man["splits"]["c14_scored"]
    progs = C.read_v19b_rows(WORK / "v19b.csv.xz", allow_ids=ids)
    csv.field_size_limit(10**8)
    pz = {}
    with open(ROOT / "data/puzzles.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in progs:
                pz[row["id"]] = Puzzle(id=row["id"], starting_values=tuple(json.loads(row["starting_values"])),
                                       targets=tuple(json.loads(row["targets"])), value_limit=int(row["value_limit"]),
                                       registers=int(row.get("registers") or 48))
    return ids, pz, progs


BANDS = [(0, 100), (100, 150), (150, 200), (200, 250), (250, 10**9)]


def band(n):
    for lo, hi in BANDS:
        if lo <= n < hi:
            return f"{lo}-{hi - 1}" if hi < 10**9 else f"{lo}+"


def cmd_audit(a):
    from santa import w4_joint as J
    from santa.io import load_puzzles
    t0 = time.process_time()
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    inc = load_incumbents()
    rows = []
    split_of = {i: "train" for i in man["splits"]["practice_train"]}
    split_of.update({i: "val_once" for i in man["splits"]["practice_val_once"]})
    for pid in sorted(inc):
        prog = [tuple(i) for i in inc[pid]["prog"]]
        r = J.audit_program(prac[pid], prog)
        r.update(id=pid, set="practice_" + split_of[pid], sha=inc[pid]["sha"])
        rows.append(r)
    ids, pz, progs = c14_programs()
    for pid in ids:
        prog = progs[pid]
        r = J.audit_program(pz[pid], prog)
        r.update(id=pid, set="c14_scored", sha=J.program_sha(prog))
        rows.append(r)
    out = ROOT / "docs/plans/w4_joint-data/audit_rows.jsonl"
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    summ = {}
    for sname in ("practice_train", "practice_val_once", "c14_scored", "practice_all"):
        rs = [r for r in rows if r["set"] == sname or (sname == "practice_all" and r["set"].startswith("practice"))]
        tot = sum(r["n_writes"] for r in rs)
        d = dict(n=len(rs), writes=tot, distinct=sum(r["n_distinct"] for r in rs),
                 ceiling=sum(r["ceiling"] for r in rs), puzzles_with_repeats=sum(1 for r in rs if r["ceiling"] > 0),
                 unread_non_target=sum(r["unread_non_target"] for r in rs))
        d["ceiling_pct"] = round(100 * d["ceiling"] / tot, 3)
        byl, byt = {}, {}
        for r in rs:
            for key, tab in ((band(r["n_writes"]), byl), (r["n_targets"] // 5 * 5, byt)):
                e = tab.setdefault(str(key), dict(n=0, writes=0, ceiling=0))
                e["n"] += 1; e["writes"] += r["n_writes"]; e["ceiling"] += r["ceiling"]
        d["by_length_band"] = byl
        d["by_target_count_bin5"] = byt
        summ[sname] = d
    need = man["objective"]["required_saving"]
    summ["scenarios"] = {"required_saving": need, "pct_of_v19b": round(100 * need / man["objective"]["baseline_total"], 3),
                         "wins_500_each": round(need / 500, 2), "wins_250_each": round(need / 250, 2),
                         "share_f_needs_reduction_pct": {str(f): round(10.0 / f, 1) for f in (1.0, 0.75, 0.5, 0.25)}}
    (ROOT / "docs/plans/w4_joint-data/audit_summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True))
    ledger({"mode": "audit", "cpu": time.process_time() - t0})
    print(json.dumps(summ, indent=1, sort_keys=True))


def train_incumbents():
    from santa.io import load_puzzles
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    inc = load_incumbents()
    return [(pid, prac[pid], [tuple(i) for i in inc[pid]["prog"]]) for pid in man["splits"]["practice_train"]]


def cmd_windows(a):
    from santa import w4_joint as J
    t0 = time.process_time()
    rows, none = [], []
    for pid, pz, prog in train_incumbents():
        ws = J.freeze_windows(pz, prog)
        for w in ws:
            wi = J.window_info(pz, prog, w["s"], w["e"])
            w.update(id=pid, length=len(prog), n_live_in=len(wi["A"]), demands=wi["demands"], prefix_hash=wi["prefix_hash"])
            rows.append(w)
        if len(ws) < 2:
            none.append((pid, [w["kind"] for w in ws]))
    out = ROOT / "docs/plans/w4_joint-data/windows_train.jsonl"
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    ledger({"mode": "windows", "cpu": time.process_time() - t0})
    print(len(rows), "windows; parents missing a window:", none)


def cmd_identity(a):
    from santa import w4_joint as J
    t0 = time.process_time()
    res = []
    for pid, pz, prog in train_incumbents():
        defs, pos, order, exact = J.prog_dag(pz, prog)
        base = J.program_sha(prog)
        for line in (ROOT / "docs/plans/w4_joint-data/windows_train.jsonl").read_text().splitlines():
            w = json.loads(line)
            if w["id"] != pid:
                continue
            wi = J.window_info(pz, prog, w["s"], w["e"])
            pools, _ = J.build_pool(pz, defs, wi)
            nd = J.arm_B(pools, wi["demands"])
            d2, p2 = J.splice_dag(defs, pos, wi, nd)
            info = {}
            new = J.full_program(pz, d2, p2, info)
            res.append(dict(id=pid, kind=w["kind"], s=w["s"], e=w["e"], same_sha=new is not None and J.program_sha(new) == base,
                            len_new=None if new is None else len(new), len_base=len(prog), window_writes=w["e"] - w["s"],
                            union_cost=len(nd)))
    (ROOT / "docs/plans/w4_joint-data/identity_splice.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in res))
    ledger({"mode": "identity", "cpu": time.process_time() - t0})
    print(len(res), "identity splices; identical sha:", sum(r["same_sha"] for r in res), "union==window:",
          sum(r["union_cost"] == r["window_writes"] for r in res))


def window_rows():
    return [json.loads(l) for l in (ROOT / "docs/plans/w4_joint-data/windows_train.jsonl").read_text().splitlines()]


def plan_sets(pools, D, nd_by_arm):
    return nd_by_arm


def cmd_enumerate(a):
    """Pools, arms B/I/J/T per frozen window; virtual costs, B&B vs Cartesian cross-check. No physical splice."""
    from santa import w4_joint as J
    import math
    t0 = time.process_time()
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    rows = []
    wl = window_rows() if a.source == "frozen" else [dict(id=i, kind=k, s=s0, e=e0) for i, k, s0, e0 in tref_windows(a.source, a.size)]
    for w in wl:
        pz, prog = inc[w["id"]]
        defs, pos, order, exact = J.prog_dag(pz, prog)
        wi = J.window_info(pz, prog, w["s"], w["e"])
        D = wi["demands"]
        if len(D) < 2 or len(wi["vals"]) - len(D) < 1:
            continue
        c0 = time.process_time()
        pools, log = J.build_pool(pz, defs, wi)
        c1 = time.process_time()
        nB = J.arm_B(pools, D)
        nI, pickI, whyI = J.arm_I(pools, D)
        bb, visits, complete = J.branch_and_bound(pools, D, topk=3)
        c2 = time.process_time()
        prod = math.prod(len(pools[t]) for t in D)
        xcheck = {"mode": None}
        if prod <= 300_000:
            cp, ntu, nval = J.cartesian(pools, D, topk=3)
            xcheck = dict(mode="full", tuples=ntu, valid=nval, match=cp == bb)
        else:
            small = {t: pools[t][:3] for t in D}
            cp, ntu, nval = J.cartesian(small, D, topk=3)
            bs, _, _ = J.branch_and_bound(small, D, topk=3)
            xcheck = dict(mode="top3_pool", tuples=ntu, valid=nval, match=cp == bs)
        if a.no_T:
            full, bt, vt, ct = {t: [] for t in D}, [(None, ())], 0, None
        else:
            full, _ = J.build_pool(pz, defs, wi, uncapped=True)
            bt, vt, ct = J.branch_and_bound(full, D, topk=3, node_cap=400_000)
        c3 = time.process_time()
        rows.append(dict(id=w["id"], kind=w["kind"], s=w["s"], e=w["e"], n_writes=len(wi["vals"]), n_demands=len(D),
                         n_entry=len(wi["A"]), pool_sizes=[len(pools[t]) for t in D], pool_log={str(t): v for t, v in log.items()},
                         cost_B=len(nB), cost_I=len(nI), why_I=whyI, cost_J=bb[0][0] if bb else None,
                         J_top=[c for c, _ in bb], J_idx=[list(i) for _, i in bb], J_visits=visits, J_complete=complete,
                         cost_T=bt[0][0] if bt else None, T_visits=vt, T_complete=ct,
                         T_pool_sizes=[len(full[t]) for t in D], xcheck=xcheck,
                         cpu_pool=c1 - c0, cpu_search=c2 - c1, cpu_T=c3 - c2))
    (ROOT / f"docs/plans/w4_joint-data/enumerate_{a.source}.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    ledger({"mode": "enumerate", "cpu": time.process_time() - t0})
    n = len(rows)
    print(n, "windows;  sum cost B", sum(r["cost_B"] for r in rows), "I", sum(r["cost_I"] for r in rows),
          "J", sum(r["cost_J"] for r in rows), "T", sum((r["cost_T"] or 0) for r in rows))
    print("J<B:", sum(r["cost_J"] < r["cost_B"] for r in rows), "I<B:", sum(r["cost_I"] < r["cost_B"] for r in rows),
          "T<B:", sum((r["cost_T"] or 99) < r["cost_B"] for r in rows), "T<J:", sum((r["cost_T"] or 99) < r["cost_J"] for r in rows),
          "J<I:", sum(r["cost_J"] < r["cost_I"] for r in rows))
    print("xcheck all match:", all(r["xcheck"]["match"] for r in rows), "T complete:", sum(bool(r["T_complete"]) for r in rows))


def tref_windows(source, size):
    if source == "frozen":
        return [(w["id"], w["kind"], w["s"], w["e"]) for w in window_rows()]
    out = []
    for pid, pz, prog in train_incumbents():                 # exploratory tiling: not part of the frozen list
        from santa import w4_joint as J
        if not J.prog_dag(pz, prog)[3]:
            continue
        for s0 in range(12 + (3 if source == "scan3" else 0), len(prog) - size + 1, size):
            out.append((pid, source, s0, s0 + size))
    return out


def cmd_tref(a):
    """T arm: exact relaxed helper oracle (helper_pulse.decide) asking whether any DAG over the entry values
    produces all demands with strictly fewer writes than the original window. Scope: relaxed_full, unlimited
    registers, entry operand set = live-in + starts, helpers anywhere in 1..limit."""
    from santa import w4_joint as J
    from santa.helper_pulse import decide
    from santa.pulse_types import Query, Limits
    t0 = time.process_time()
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    rows = []
    for pid, kind, s0, e0 in tref_windows(a.source, a.size):
        if time.process_time() - t0 > a.cpu_cap:
            rows.append(dict(id=pid, kind=kind, s=s0, e=e0, status="not_run_cpu_cap"))
            continue
        pz, prog = inc[pid]
        wi = J.window_info(pz, prog, s0, e0)
        D = frozenset(wi["demands"])
        h = len(wi["vals"]) - len(D)
        row = dict(id=pid, kind=kind, s=s0, e=e0, n_writes=len(wi["vals"]), n_demands=len(D), h_orig=h)
        if len(D) < 2 or h < 1:
            row["status"] = "ineligible"
            rows.append(row)
            continue
        c = time.process_time()
        d = decide(Query(starts=frozenset(wi["A"]), free=D, goals=D, limit=pz.value_limit), h - 1, Limits.seconds(a.sec))
        row.update(status=d.status, helper_lb=d.helper_lb, exhausted=d.exhausted, cpu=round(time.process_time() - c, 3),
                   nodes=d.stats.get("nodes"))
        if d.status == "feasible":
            row["witness"] = [[r.result, r.op, r.left, r.right] for r in d.recipes]
        rows.append(row)
    (ROOT / f"docs/plans/w4_joint-data/tref_{a.source}.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    ledger({"mode": "tref_" + a.source, "cpu": time.process_time() - t0})
    import collections
    print(collections.Counter(r["status"] for r in rows), "cpu", round(time.process_time() - t0, 1))


def cmd_phys(a):
    """Physical splice of every feasible T witness (frozen and scan): whole-puzzle allocation + check_program."""
    from santa import w4_joint as J
    t0 = time.process_time()
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    out = []
    for src in ("frozen", "scan", "scan3"):
        path = ROOT / f"docs/plans/w4_joint-data/tref_{src}.jsonl"
        for line in path.read_text().splitlines():
            r = json.loads(line)
            if r.get("status") != "feasible":
                continue
            pz, prog = inc[r["id"]]
            nodes = [tuple(x) for x in r["witness"]]
            res = J.physical_trial(pz, prog, r["s"], r["e"], nodes)
            res.update(id=r["id"], source=src, s=r["s"], e=r["e"], arm="T")
            if res.get("prog"):
                (WORK / "progs").mkdir(exist_ok=True)
                (WORK / "progs" / f"{r['id']}_{r['s']}_T.json").write_text(json.dumps(res["prog"]))
                res["prog_file"] = f"{r['id']}_{r['s']}_T.json"
                del res["prog"]
            out.append(res)
            print(r["id"], r["s"], {k: v for k, v in res.items() if k not in ("id",)}, flush=True)
    # J and I arms on every scan/frozen window whose virtual union is strictly smaller than the original window
    for src in ("frozen", "scan", "scan3"):
        for line in (ROOT / f"docs/plans/w4_joint-data/enumerate_{src}.jsonl").read_text().splitlines():
            r = json.loads(line)
            if min(r["cost_I"], r["cost_J"]) >= r["cost_B"]:
                continue
            pz, prog = inc[r["id"]]
            defs, pos, order, exact = J.prog_dag(pz, prog)
            wi = J.window_info(pz, prog, r["s"], r["e"])
            D = wi["demands"]
            pools, _ = J.build_pool(pz, defs, wi)
            arms = {}
            if r["cost_J"] < r["cost_B"]:
                bb, _, _ = J.branch_and_bound(pools, D, topk=3)           # several feasible unions (top 3)
                for rank, (c, idx) in enumerate(bb):
                    if c < r["cost_B"]:
                        nd, _, _ = J.merge([pools[t][i] for t, i in zip(D, idx)])
                        arms[f"J{rank}"] = nd
            if r["cost_I"] < r["cost_B"]:
                arms["I"] = J.arm_I(pools, D)[0]
            for arm, nd in arms.items():
                res = J.physical_trial(pz, prog, r["s"], r["e"], J.topo_nodes(nd))
                res.update(id=r["id"], source=src, s=r["s"], e=r["e"], arm=arm)
                if res.get("prog"):
                    (WORK / "progs").mkdir(exist_ok=True)
                    (WORK / "progs" / f"{r['id']}_{r['s']}_{arm}.json").write_text(json.dumps(res["prog"]))
                    res["prog_file"] = f"{r['id']}_{r['s']}_{arm}.json"
                    del res["prog"]
                out.append(res)
                print(r["id"], r["s"], arm, {k: v for k, v in res.items() if k in ("ok", "virtual", "base", "new", "delta", "reason")}, flush=True)
    (ROOT / "docs/plans/w4_joint-data/phys_trials.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in out))
    ledger({"mode": "phys", "cpu": time.process_time() - t0})


def cmd_export(a):
    """Interface release: w4_contract state records (scope fixed_window) + candidate first actions per window."""
    from santa import w4_joint as J
    from santa import w4_contract as C
    import hashlib
    t0 = time.process_time()
    outdir = ROOT / "docs/plans/w4_exchange/w4_joint"
    outdir.mkdir(parents=True, exist_ok=True)
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    tw = {}
    for src in ("frozen", "scan"):
        for line in (ROOT / f"docs/plans/w4_joint-data/tref_{src}.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r.get("status") == "feasible":
                tw[(r["id"], r["s"], r["e"])] = [tuple(x) for x in r["witness"]]
    wl = [dict(w, src="frozen") for w in window_rows()]
    seen = {(w["id"], w["s"], w["e"]) for w in wl}
    wl += [dict(id=i, kind=k, s=s0, e=e0, src="scan") for i, k, s0, e0 in tref_windows("scan", 6) if (i, s0, e0) not in seen]
    states, cands = [], []
    for w in wl:
        pz, prog = inc[w["id"]]
        defs, pos, order, exact = J.prog_dag(pz, prog)
        wi = J.window_info(pz, prog, w["s"], w["e"])
        D = wi["demands"]
        if len(D) < 2 or len(wi["vals"]) - len(D) < 1:
            continue
        st = J.window_state(pz, prog, wi, "train", w["kind"])
        pools, log = J.build_pool(pz, defs, wi)
        plans = {"B": [(v,) + tuple(defs[v]) for v in wi["vals"]]}
        nI, _, _ = J.arm_I(pools, D)
        plans["I"] = J.topo_nodes(nI)
        bb, _, _ = J.branch_and_bound(pools, D, topk=1)
        nJ, _, _ = J.merge([pools[t][i] for t, i in zip(D, bb[0][1])])
        plans["J"] = J.topo_nodes(nJ)
        for t in D:
            for k, r in enumerate(pools[t]):
                plans[f"pool:{t}:{k}"] = list(r["nodes"])
        if (w["id"], w["s"], w["e"]) in tw:
            plans["T"] = list(tw[(w["id"], w["s"], w["e"])])
        base_w = versioned = None
        vr = J.versioned_replay(pz, prog)["writes"][w["s"]]
        base_act = C.make_action(vr["op"], vr["a"], vr["b"], pz.value_limit)
        acts = {base_act["action_id"]: dict(action=base_act, plans=["baseline"], baseline=True)}
        regvals = {x for x in wi["entry_regs"] if x is not None}
        nonreg = 0
        for pid, nodes in plans.items():
            for v, op, x, y in J.ready_writes(nodes, wi["A"]):
                if x not in regvals or y not in regvals:
                    nonreg += 1                       # relaxed-ready (a dead start) but not in an entry register
                    continue
                try:
                    act = C.make_action(op, x, y, pz.value_limit)
                except C.ContractError:
                    continue
                e = acts.setdefault(act["action_id"], dict(action=act, plans=[], baseline=False))
                e["plans"].append(pid)
        er = wi["entry_regs"]
        for e in acts.values():
            ins = e["action"]["inputs"]
            e["src_slots"] = [er.index(x) if x in er else None for x in ins]
            e["baseline_dst"] = vr["dst"] if e["baseline"] else None
            e["plans"] = sorted(set(e["plans"]))
        acts_l = [acts[k] for k in sorted(acts)]
        row = dict(schema="w4_joint.candidates.v1", parent=pz.id, split="train", window=[w["s"], w["e"]], kind=w["kind"],
                   source=w["src"], state_key=st["state_key"], demands=D,
                   actions=acts_l, n_excluded_not_in_registers=nonreg, arm_virtual={k: len(v) for k, v in plans.items() if not k.startswith("pool:")})
        row["candidate_set_hash"] = C.sha([e["action"]["action_id"] for e in acts_l])
        row["row_hash"] = C.sha(row)
        states.append(C.dumps(st))
        cands.append(C.canonical_json(row))
    (outdir / f"states_{a.version}.jsonl").write_text("\n".join(states) + "\n")
    (outdir / f"candidates_{a.version}.jsonl").write_text("\n".join(cands) + "\n")
    sums = ""
    for fn in sorted(outdir.glob("*.jsonl")):
        sums += f"{hashlib.sha256(fn.read_bytes()).hexdigest()}  {fn.name}\n"
    (outdir / "SHA256SUMS").write_text(sums)
    ledger({"mode": "export", "cpu": time.process_time() - t0})
    print(len(states), "states", len(cands), "candidate rows;", sums)


def cmd_lns(a):
    """Matched 10 s value_lns.improve, seeds 0-2, control vs each spliced arm program (per parent)."""
    from santa import w4_joint as J
    from santa import value_lns
    from santa.verify import check_program
    t0 = time.process_time()
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    trials = [json.loads(l) for l in (ROOT / "docs/plans/w4_joint-data/phys_trials.jsonl").read_text().splitlines()]
    out = []
    for pid in a.parents:
        pz, prog = inc[pid]
        arms = {"control": prog}
        seen_sha = {}
        for t in trials:
            if t["id"] == pid and t.get("ok") and t["delta"] < 0 and t["arm"] in ("T", "J0"):
                if t["sha"] in seen_sha:
                    continue
                seen_sha[t["sha"]] = t["arm"]
                arms[f"{t['arm']}@{t['s']}"] = [tuple(i) for i in json.loads((WORK / "progs" / t["prog_file"]).read_text())]
        sq = WORK / "progs" / f"{pid}_seq.json"
        if sq.exists() and a.seq:
            arms["seq"] = [tuple(i) for i in json.loads(sq.read_text())]
        for arm, p0 in arms.items():
            if arm in a.skip_arms.split(","):
                continue
            for seed in (0, 1, 2):
                c = time.process_time()
                res = value_lns.improve(pz, p0, time_limit=a.sec, seed=seed)
                check_program(pz, res)
                row = dict(id=pid, arm=arm, seed=seed, start=len(p0), lns=len(res), cpu=round(time.process_time() - c, 2),
                           sha=J.program_sha(res))
                (WORK / "progs").mkdir(exist_ok=True)
                (WORK / "progs" / f"{pid}_{arm}_lns{seed}.json").write_text(json.dumps([list(i) for i in res]))
                out.append(row)
                print(row, flush=True)
    with open(ROOT / "docs/plans/w4_joint-data/lns_matched.jsonl", "a") as f:
        for r in out:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    ledger({"mode": "lns " + " ".join(a.parents), "cpu": time.process_time() - t0})


def cmd_seq(a):
    """Sequential application of accepted T edits on one parent with refreshed snapshots. Windows are taken in
    index order; one that overlaps an already accepted original window is skipped; each later window is
    re-located by its value set in the CURRENT program, its decision re-run on the refreshed entry set, and the
    splice accepted only if the verified whole-program length is strictly shorter."""
    from santa import w4_joint as J
    from santa.helper_pulse import decide
    from santa.pulse_types import Query, Limits
    t0 = time.process_time()
    inc = {pid: (pz, prog) for pid, pz, prog in train_incumbents()}
    wins = {}
    for src in ("scan", "scan3"):
        for line in (ROOT / f"docs/plans/w4_joint-data/tref_{src}.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r.get("status") == "feasible":
                wins.setdefault(r["id"], []).append(r)
    out = []
    for pid, ws in sorted(wins.items()):
        pz, prog0 = inc[pid]
        cur = prog0
        taken = []
        vals_of = {}
        for r in sorted(ws, key=lambda r: r["s"]):
            wi0 = J.window_info(pz, prog0, r["s"], r["e"])
            row = dict(id=pid, s=r["s"], e=r["e"], cur_len=len(cur))
            if any(not (r["e"] <= s2 or e2 <= r["s"]) for s2, e2 in taken):
                row["status"] = "skipped_overlap"
                out.append(row)
                continue
            idx = [i for i, w in enumerate(J.versioned_replay(pz, cur)["writes"]) if w["v"] in wi0["W"]]
            if not idx or idx[-1] - idx[0] + 1 != len(idx) or len(idx) != len(wi0["vals"]):
                row["status"] = "refresh_rejected_noncontiguous"
                out.append(row)
                continue
            s1, e1 = idx[0], idx[-1] + 1
            wi = J.window_info(pz, cur, s1, e1)
            D = frozenset(wi["demands"])
            d = decide(Query(starts=frozenset(wi["A"]), free=D, goals=D, limit=pz.value_limit), len(wi["vals"]) - len(D) - 1, Limits.seconds(2))
            row.update(refreshed=[s1, e1], decision=d.status)
            if d.status != "feasible":
                row["status"] = "not_feasible_after_refresh"
                out.append(row)
                continue
            res = J.physical_trial(pz, cur, s1, e1, [(x.result, x.op, x.left, x.right) for x in d.recipes])
            if res.get("ok") and res["new"] < len(cur):
                cur = [tuple(i) for i in res["prog"]]
                taken.append((r["s"], r["e"]))
                row.update(status="accepted", new_len=len(cur))
            else:
                row["status"] = "rejected_not_shorter"
                row["trial"] = {k: v for k, v in res.items() if k != "prog"}
            out.append(row)
        if len(cur) < len(prog0):
            (WORK / "progs").mkdir(exist_ok=True)
            (WORK / "progs" / f"{pid}_seq.json").write_text(json.dumps([list(i) for i in cur]))
        print(pid, len(prog0), "->", len(cur), [(o["s"], o["status"]) for o in out if o["id"] == pid], flush=True)
    (ROOT / "docs/plans/w4_joint-data/sequential.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in out))
    ledger({"mode": "seq", "cpu": time.process_time() - t0})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rebuild")
    r.add_argument("ids", nargs="+")
    r.set_defaults(fn=cmd_rebuild)
    sub.add_parser("audit").set_defaults(fn=cmd_audit)
    sub.add_parser("windows").set_defaults(fn=cmd_windows)
    sub.add_parser("identity").set_defaults(fn=cmd_identity)
    en = sub.add_parser("enumerate")
    en.add_argument("--source", choices=["frozen", "scan", "scan3"], default="frozen")
    en.add_argument("--size", type=int, default=6)
    en.add_argument("--no-T", action="store_true")
    en.set_defaults(fn=cmd_enumerate)
    sub.add_parser("phys").set_defaults(fn=cmd_phys)
    sub.add_parser("seq").set_defaults(fn=cmd_seq)
    ln = sub.add_parser("lns")
    ln.add_argument("parents", nargs="+")
    ln.add_argument("--sec", type=float, default=10.0)
    ln.add_argument("--seq", action="store_true")
    ln.add_argument("--skip-arms", default="")
    ln.set_defaults(fn=cmd_lns)
    ex = sub.add_parser("export")
    ex.add_argument("--version", default="v1")
    ex.set_defaults(fn=cmd_export)
    t = sub.add_parser("tref")
    t.add_argument("--source", choices=["frozen", "scan", "scan3"], default="frozen")
    t.add_argument("--sec", type=float, default=2.0)
    t.add_argument("--size", type=int, default=6)
    t.add_argument("--cpu-cap", type=float, default=250.0)
    t.set_defaults(fn=cmd_tref)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
