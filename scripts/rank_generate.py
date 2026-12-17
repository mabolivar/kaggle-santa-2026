#!/usr/bin/env python3
"""G pilot driver (issue #7).  Subcommands: run, check, report.  See docs/plans/rank_generate-results.md."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from santa import pulse_sbalt as PS  # noqa: E402
from santa import rank_generate as G  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402
from santa import shared_helpers as SH  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
MAN = json.load(open(os.path.join(ROOT, "docs/plans/pilot_manifest.json")))
FAMS = ("chain", "qr")
EXTRA = 3                                  # nalt (8) + maxx (3) for the list-size control


def cpu() -> float:
    return time.process_time()


def motifs(puzzle, pool) -> dict:
    tg = set(puzzle.targets)
    defs = pool.defs
    uses: dict = {}
    for v, d in defs.items():
        for x in d[1:]:
            uses.setdefault(x, []).append(v)
    tt = [v for v in defs if v in tg]
    tu = [v for v in tt if any(x in tg for x in defs[v][1:])]
    helpers = [v for v in defs if v not in tg]
    memo: dict = {}

    def down(v):                              # targets in the downstream cone of v
        if v in memo:
            return memo[v]
        r = set()
        for w in uses.get(v, []):
            if w in tg:
                r.add(w)
            r |= down(w)
        memo[v] = r
        return r
    nd = [len(down(h)) for h in helpers]
    return {"targets": len(tt), "helpers": len(helpers), "targets_with_target_operand": len(tu),
            "helpers_fanout2": sum(len(uses.get(h, [])) >= 2 for h in helpers),
            "helpers_down2": sum(n >= 2 for n in nd), "mean_down_targets": round(sum(nd) / max(1, len(nd)), 3)}


def lengths(puzzle, pool) -> dict:
    t0 = cpu()
    prog, info = PS.program_of(puzzle, pool)
    return {"virtual": len(pool.defs), "physical": None if prog is None else len(prog),
            "exact_fit": info.get("exact_fit"), "verified": prog is not None, "cpu_verify": round(cpu() - t0, 4),
            "prog_sha": None if prog is None else rm.chash([list(i) for i in prog])}


def run_puzzle(puzzle, split: str, do_arms=FAMS) -> dict:
    G.reset_stats()
    acc = {k: 0.0 for k in ("base", "n11", "chain", "qr", "both", "m12")}
    tagw = {f: {} for f in ("chain", "qr", "both")}
    alts = {"chain": lambda *a: G.alternatives_ext(*a, families=("chain",), info=tagw["chain"]),
            "qr": lambda *a: G.alternatives_ext(*a, families=("qr",), info=tagw["qr"]),
            "both": lambda *a: G.alternatives_ext(*a, families=("chain", "qr"), info=tagw["both"])}
    states, snaps = [], {}
    pre_cpu = []

    def hook(dec):
        t = cpu()
        pool = dec.pool
        row = {"puzzle": puzzle.id, "split": split, "index": dec.index, "t": dec.t, "price": dec.c,
               "state": rm.state_hash(pool, dec.rem), "n_rem": len(dec.rem)}
        b = G.decide(puzzle, pool, dec, PS.alternatives, always_info=True)
        acc["base"] += cpu() - t
        bh = rm.chash(b["defs"])
        bl = len(b["lists"][dec.t])
        row["base"] = {"hash": bh, "cost": b["info"] and b["info"]["chosen"], "slot": b["slot"], "n_plans": bl,
                       "nodes": b["info"] and b["info"]["nodes"], "status": b["info"] and b["info"]["status"]}
        t = cpu()
        n = G.decide(puzzle, pool, dec, PS.alternatives, nalt=8 + EXTRA, base_len=None, always_info=True)
        acc["n11"] += cpu() - t
        row["n11"] = {"hash": rm.chash(n["defs"]), "cost": n["info"] and n["info"]["chosen"], "slot": n["slot"],
                      "n_plans": n["n_plans"]}
        for f in ("chain", "qr", "both"):
            t = cpu()
            for k in list(tagw[f]):
                tagw[f].pop(k)
            d = G.decide(puzzle, pool, dec, alts[f], base_len=bl, tags=tagw[f].get("tags"), always_info=True)
            d["tag"] = d["tag"] or (tagw[f].get("tags", {}).get(tuple(x[0] for x in d["defs"])) if d["family"]
                                    else None)
            acc[f] += cpu() - t
            h = rm.chash(d["defs"])
            row[f] = {"hash": h, "cost": d["info"] and d["info"]["chosen"], "slot": d["slot"],
                      "n_plans": d["n_plans"], "family": d["family"], "tag": d["tag"], "changed": h != bh,
                      "nodes": d["info"] and d["info"]["nodes"], "status": d["info"] and d["info"]["status"],
                      "witness_variants": sum(len(v) - 1 for v in tagw[f].get("recipes", {}).values())}
            if f in FAMS and h != bh and f not in snaps:
                sn = dec.snapshot()
                snaps[f] = {"snap": sn, "defs": d["defs"], "index": dec.index, "prefix_cpu": None}
                row[f]["first_change"] = True
        # M12 coverage (diagnostic)
        t = cpu()
        mine = G.bundles(pool, dec.rem)
        short = {x[0] for _, N in b["lists"][dec.t] for x in N}
        m12 = SH.propose(pool, dec.prices, short)
        acc["m12"] += cpu() - t
        row["qr_bundles"] = {"mine": sorted(h for h, _ in mine), "m12": sorted(x[1] for x in m12)}
        row["cpu_construct_before"] = round(cpu() - t0 - sum(acc.values()) + acc["base"], 4)
        states.append(row)
        for f in snaps:
            if snaps[f]["prefix_cpu"] is None:
                snaps[f]["prefix_cpu"] = row["cpu_construct_before"]
                snaps[f]["acc_at"] = {k: acc[k] for k in acc}
        return {"defs": b["defs"]} if not b["anchor"] else None

    t0 = cpu()
    pool, rem, _ = rm.run_loop(puzzle, nalt=8, hook=hook)
    total = cpu() - t0
    hook_all = sum(acc.values())
    ctl = lengths(puzzle, pool)
    ctl.update(arm="control", cpu_construct=round(total - hook_all, 3), cpu_base_select=round(acc["base"], 3),
               cpu=round(total - hook_all + acc["base"], 3), motifs=motifs(puzzle, pool),
               hook_cpu={k: round(v, 3) for k, v in acc.items()})
    res = {"puzzle": puzzle.id, "split": split, "control": ctl, "arms": {}, "gen_stats_pass": dict(G.STATS)}
    if do_arms:
        for f in do_arms:
            if f not in snaps:
                res["arms"][f] = {"arm": f, "changed": False, "virtual": ctl["virtual"], "physical": ctl["physical"],
                                  "cpu": round(ctl["cpu"], 3), "note": "no changed state: identical to control by determinism"}
                continue
            sn = snaps[f]
            G.reset_stats()
            t1 = cpu()
            with G.patched(families=(f,)):
                p2 = rm.continue_from(puzzle, sn["snap"], forced={"defs": sn["defs"]}, nalt=8, mode="exact", window=3)
            tail = cpu() - t1
            gen_tail = G.STATS["gen_cpu"]
            L = lengths(puzzle, p2)
            # prefix: construct up to the change + the arm's own selection cost for the prefix decisions
            prefix = sn["prefix_cpu"] + sn["acc_at"][f]
            L.update(arm=f, changed=True, first_change_index=sn["index"], cpu_prefix=round(prefix, 3),
                     cpu_tail=round(tail, 3), cpu_gen_tail=round(gen_tail, 3),
                     cpu=round(prefix + tail, 3), motifs=motifs(puzzle, p2))
            res["arms"][f] = L
    res["states"] = states
    res["cpu_total"] = round(cpu() - t0, 3)
    return res


def cmd_run(a):
    P = {p.id: p for p in load_puzzles(os.path.join(ROOT, "data/practice_puzzles.csv"))}
    ids = a.only.split(",") if a.only else MAN["splits"][a.split]
    out = os.path.join(ROOT, a.out)
    os.makedirs(out, exist_ok=True)
    fn = os.path.join(out, f"rows_{a.split}.jsonl")
    done = set()
    if os.path.exists(fn):
        for ln in open(fn):
            done.add(json.loads(ln)["puzzle"])
    used = 0.0
    for pid in ids:
        if pid in done:
            continue
        if used >= a.cpu_chunk:
            print("chunk cap reached; stop between puzzles", flush=True)
            break
        t0, w0 = cpu(), time.time()
        r = run_puzzle(P[pid], a.split, tuple(a.arms.split(',')))
        r["manifest_hash"] = MAN["manifest_hash"]
        r["wall"] = round(time.time() - w0, 2)
        with open(fn, "a") as f:
            f.write(json.dumps(r) + "\n")
        with open(os.path.join(out, "cpu_ledger.jsonl"), "a") as f:
            f.write(json.dumps({"puzzle": pid, "split": a.split, "cpu": round(cpu() - t0, 2), "wall": r["wall"],
                                "phase": "run"}) + "\n")
        used += cpu() - t0
        c = r["control"]
        print(pid, "ctl", c["virtual"], c["physical"], "arms", {k: (v["virtual"], v["physical"]) for k, v in r["arms"].items()},
              "cpu", round(cpu() - t0, 1), flush=True)


def cmd_check(a):
    P = {p.id: p for p in load_puzzles(os.path.join(ROOT, "data/practice_puzzles.csv"))}
    p = P[a.puzzle]
    t0 = cpu()
    ref = PS.construct_alt(p, nalt=8, mode="exact", window=3)
    c_ref = cpu() - t0
    with G.patched(families=()):
        t0 = cpu()
        z, _, _ = rm.run_loop(p, nalt=8)
        c_z = cpu() - t0
    same_zero = list(ref.defs.items()) == list(z.defs.items())
    r = run_puzzle(p, "train")
    ctl_same = r["control"]["virtual"] == len(ref.defs)
    with G.patched(families=("chain",)):
        full, _, _ = rm.run_loop(p, nalt=8)
    res = {"puzzle": a.puzzle, "zero_intervention_defs_identical": same_zero, "hook_control_virtual_equal": ctl_same,
           "cpu_ref": round(c_ref, 2), "cpu_zero": round(c_z, 2)}
    for f in FAMS:
        with G.patched(families=(f,)):
            fullf, _, _ = rm.run_loop(p, nalt=8)
        arm = r["arms"][f]
        res[f"{f}_resume_vs_full_virtual"] = [arm["virtual"], len(fullf.defs)]
        res[f"{f}_changed"] = arm["changed"]
    print(json.dumps(res))


def cmd_trace(a):
    """Downstream-loss diagnostic: committed definitions after each decision, control vs chain arm (full runs)."""
    P = {p.id: p for p in load_puzzles(os.path.join(ROOT, "data/practice_puzzles.csv"))}
    out = {}
    for pid in a.puzzle.split(","):
        p = P[pid]
        tr = {}
        for arm, fams in (("control", None), ("chain", ("chain",))):
            seq = []

            def hook(dec, seq=seq):
                seq.append((dec.index, len(dec.pool.defs), len(dec.rem), dec.c))

            t0 = cpu()
            if fams:
                with G.patched(families=fams):
                    pool, _, _ = rm.run_loop(p, nalt=8, hook=hook)
            else:
                pool, _, _ = rm.run_loop(p, nalt=8, hook=hook)
            tr[arm] = {"seq": seq, "final": len(pool.defs), "cpu": round(cpu() - t0, 2)}
        c, h = tr["control"]["seq"], tr["chain"]["seq"]
        first_div = next((i for i, (x, y) in enumerate(zip(c, h)) if x[1:3] != y[1:3]), None)
        delta = [(x[0], y[1] - x[1], x[2], y[2]) for x, y in zip(c, h)]
        out[pid] = {"control_final": tr["control"]["final"], "arm_final": tr["chain"]["final"],
                    "first_divergent_decision": first_div, "delta_defs_by_decision": delta,
                    "n_decisions": [len(c), len(h)], "cpu": [tr["control"]["cpu"], tr["chain"]["cpu"]]}
    json.dump(out, open(os.path.join(ROOT, a.out), "w"))
    for pid, o in out.items():
        print(pid, o["control_final"], o["arm_final"], "first div", o["first_divergent_decision"], "n", o["n_decisions"])
        print("  delta(defs) by decision:", [d[1] for d in o["delta_defs_by_decision"]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--split", default="train")
    r.add_argument("--only")
    r.add_argument("--arms", default="chain,qr")
    r.add_argument("--out", default="docs/plans/rank_generate-data")
    r.add_argument("--cpu-chunk", type=float, default=600)
    c = sp.add_parser("check")
    c.add_argument("--puzzle", default="practice_0007")
    t = sp.add_parser("trace")
    t.add_argument("--puzzle", required=True)
    t.add_argument("--out", default="docs/plans/rank_generate-data/trace.json")
    a = ap.parse_args()
    {"run": cmd_run, "check": cmd_check, "trace": cmd_trace}[a.cmd](a)
