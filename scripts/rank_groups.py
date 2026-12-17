#!/usr/bin/env python3
"""R4 group teacher (rank_groups): does changing the first target's two window partners change and improve
the committed action?  Opt-in research script; no solver default changes.

  smoke                                   deterministic tiny run (synthetic families + one tiny practice puzzle)
  stagea  --manifest M [--ids a,b]        per pilot TRAIN puzzle: one anchor replay, the 4 sampled states,
                                          partner lists (nalt=8, 5 partners), exact singles/pairs/triples,
                                          rule choices, distinct first actions, U7-equivalence check.
                                          Appends to submissions/rank_groups/stagea.jsonl (resumable).
  forks   --manifest M [--ids a,b]        per puzzle: replay once, fork once per distinct first action
                                          (anchor-action fork reused from r0_states unless --verify-anchor),
                                          finish with the anchor continuation (nalt=1), squeeze+check_program.
                                          Appends to submissions/rank_groups/forks.jsonl (resumable, budget-capped).
  rows / report                           build schema-v1 rows and the analysis summary.

Timed modes must run on a bench lane:
  flock /home/user/wt2/bench2.lock taskset -c 2 env OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 \
      OPENBLAS_NUM_THREADS=1 PYTHONPATH=src python3 scripts/rank_groups.py stagea --manifest ...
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_groups as rg  # noqa: E402
from santa import rank_manifest as rm  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.pulse_sbalt import program_of  # noqa: E402

OUT = ROOT / "submissions" / "rank_groups"
STATES = Path("/home/user/wt2/exchange/r0_states.jsonl")
BUDGET_S = 1800.0
CONT = "anchor_nalt1"          # the one fixed continuation: run_loop(K=128, nalt=1) from the forked state
PRIORITY = ("u7", "pairaff", "random", "teacher", "pairaff_i")


def jl(path):
    return [json.loads(l) for l in open(path)] if Path(path).exists() else []


def append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def spent():
    return sum(r["cpu_total_s"] for r in jl(OUT / "stagea.jsonl")) + sum(r["cpu_s"] for r in jl(OUT / "forks.jsonl"))


def load(args):
    m = json.loads(Path(args.manifest).read_text())
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    r0 = {r["puzzle"]: r for r in jl(STATES)}
    ids = args.ids.split(",") if args.ids else m["splits"]["pilot_train"]
    assert all(i in m["splits"]["pilot_train"] for i in ids), "R4 labels pilot TRAIN puzzles only"
    return m, prac, r0, ids


def capture(p, r0rec):
    """One anchor replay; deep-copied snapshots (+ the decision's t/steps/prices) at the sampled indices."""
    snaps = {}

    def h(d):
        if d.index in r0rec["indices"]:
            snaps[d.index] = (d.snapshot(), d.t, d.steps, d.prices)

    t0 = time.process_time()
    rm.run_loop(p, K=128, nalt=1, hook=h)
    for k, idx in enumerate(r0rec["indices"]):
        if snaps[idx][0]["state"] != r0rec["states"][k]:
            raise RuntimeError(f"{p.id}@{idx}: state hash mismatch vs r0_states")
    return snaps, time.process_time() - t0


def u7_first(p, snap, idx, n):
    """The real U7 (nalt=8, exact, window=3) first commitment from this snapshot (first n new defs)."""
    pool = copy.deepcopy(snap["pool"])
    base = len(pool.defs)
    out, _, _ = rm.run_loop(p, K=128, nalt=8, mode="exact", window=3, pool=pool, rem=set(snap["rem"]),
                            start_index=idx, stop_at=idx + 1)
    return [[v, *out.defs[v]] for v in sorted(out.defs, key=out.pos.get)][base: base + n]


def stagea(args):
    m, prac, r0, ids = load(args)
    done = {(r["puzzle"]) for r in jl(OUT / "stagea.jsonl")}
    for pid in ids:
        if pid in done:
            continue
        if pid not in r0:
            print(pid, "not yet in r0_states; skipped", flush=True)
            continue
        if spent() > BUDGET_S:
            print("budget cap reached", flush=True)
            break
        p = prac[pid]
        snaps, cpu_replay = capture(p, r0[pid])
        states = []
        cpu_teacher = cpu_verify = 0.0
        for idx in r0[pid]["indices"]:
            snap, t, steps, prices = snaps[idx]
            t0 = time.process_time()
            res = rg.evaluate_state(snap["pool"], p, t, steps, prices, snap["state"])
            cpu_teacher += time.process_time() - t0
            t0 = time.process_time()
            u7ok = None
            if res["triples"]:
                u7 = res["triples"][res["choice"]["u7"]]
                u7ok = u7_first(p, snap, idx, len(u7["first"])) == u7["first"]
            cpu_verify += time.process_time() - t0
            if snap["state"] != rm.state_hash(snap["pool"], snap["rem"]):
                raise RuntimeError("teacher mutated the snapshot")
            res["ranks"] = {str(k): v for k, v in res["ranks"].items()}
            res["nalt"] = {str(k): v for k, v in res["nalt"].items()}
            res["single"] = {str(k): v for k, v in res["single"].items()}
            states.append({"index": idx, "state": snap["state"], "t": t,
                           "u7_equivalent": u7ok, **res})
        rec = {"puzzle": pid, "family": p.family, "D": r0[pid]["D"], "anchor_virtual": r0[pid]["virtual"],
               "anchor_physical": r0[pid]["physical"], "anchor_cpu_s": r0[pid]["cpu_s"], "states": states,
               "cpu_replay_s": round(cpu_replay, 3), "cpu_teacher_s": round(cpu_teacher, 3),
               "cpu_verify_s": round(cpu_verify, 3),
               "cpu_total_s": round(cpu_replay + cpu_teacher + cpu_verify, 3), "manifest": m["manifest_hash"]}
        append(OUT / "stagea.jsonl", rec)
        nd = [s["n_distinct"] for s in states]
        print(pid, "distinct", nd, "u7eq", [s["u7_equivalent"] for s in states], "cpu", rec["cpu_total_s"],
              "spent", round(spent(), 1), flush=True)


def plan_forks(st):
    """Distinct first actions of a state in fork-priority order: [(action_hash, rules choosing it)]."""
    out, seen = [], set()
    for rule in PRIORITY:
        if rule in st["choice"]:
            a = st["triples"][st["choice"][rule]]["action"]
            if a not in seen:
                seen.add(a)
                out.append(a)
    for a in st["actions"]:
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out


def forks(args):
    m, prac, r0, ids = load(args)
    sa = {r["puzzle"]: r for r in jl(OUT / "stagea.jsonl")}
    done = {(r["puzzle"], r["state"], r["action"]) for r in jl(OUT / "forks.jsonl")}
    for pid in ids:
        if pid not in sa:
            continue
        rec = sa[pid]
        todo = []
        for st in rec["states"]:
            for a in plan_forks(st):
                info = st["actions"][a]
                if info["first_is_anchor"] and not args.verify_anchor:
                    continue
                if (pid, st["state"], a) not in done:
                    todo.append((st, a))
        if not todo:
            continue
        if spent() > BUDGET_S:
            print("budget cap reached; remaining puzzles not forked", flush=True)
            break
        p = prac[pid]
        snaps, cpu_replay = capture(p, r0[pid])
        append(OUT / "forks.jsonl", {"puzzle": pid, "state": None, "action": "replay", "cpu_s": round(cpu_replay, 3)})
        for st, a in todo:
            if spent() > BUDGET_S:
                print("budget cap reached inside", pid, flush=True)
                return
            snap, t, steps, prices = snaps[st["index"]]
            info = st["actions"][a]
            forced = {"steps": steps} if info["first_is_anchor"] else {"defs": [tuple(x) for x in info["first"]]}
            t0 = time.process_time()
            pool = rm.continue_from(p, snap, forced=forced)            # anchor continuation (nalt=1)
            prog, pinfo = program_of(p, pool)                         # squeeze + check_program
            cpu = time.process_time() - t0
            out = {"puzzle": pid, "state": st["state"], "index": st["index"], "action": a,
                   "first_is_anchor": info["first_is_anchor"], "virtual": len(pool.defs),
                   "needed": pinfo.get("values"), "physical": None if prog is None else len(prog),
                   "verified": prog is not None, "continuation": CONT, "cpu_s": round(cpu, 3),
                   "program_sha": None if prog is None else hashlib.sha256(json.dumps(prog).encode()).hexdigest()[:16]}
            append(OUT / "forks.jsonl", out)
            print(pid, st["index"], a, "anchor" if info["first_is_anchor"] else "alt", out["virtual"], out["physical"],
                  "cpu", out["cpu_s"], "spent", round(spent(), 1), flush=True)


# ---------------------------------------------------------------------------------------------- analysis
def outcome_table():
    """Per state: rule -> (physical, virtual) of its first action under the anchor continuation."""
    sa = jl(OUT / "stagea.jsonl")
    fk = {(r["puzzle"], r["state"], r["action"]): r for r in jl(OUT / "forks.jsonl") if r.get("state")}
    rows = []
    for rec in sa:
        for st in rec["states"]:
            res = {}
            for a, info in st["actions"].items():
                f = fk.get((rec["puzzle"], st["state"], a))
                if info["first_is_anchor"] and f is None:
                    res[a] = (rec["anchor_physical"], rec["anchor_virtual"], "r0")
                elif f is not None:
                    res[a] = (f["physical"], f["virtual"], "fork")
            rows.append((rec, st, res))
    return rows


def boot(deltas, n=10000, seed=0):
    if not deltas:
        return (None, None)
    rng = random.Random(seed)
    s = sorted(sum(rng.choice(deltas) for _ in deltas) for _ in range(n))
    return (s[int(0.025 * n)], s[int(0.975 * n) - 1])


def report(args):
    m = json.loads(Path(args.manifest).read_text())
    rows = outcome_table()
    sa = jl(OUT / "stagea.jsonl")
    fk = [r for r in jl(OUT / "forks.jsonl") if r.get("state")]
    summ = {"manifest": m["manifest_hash"], "puzzles": len(sa), "states": len(rows),
            "cpu": {"replay": round(sum(r["cpu_replay_s"] for r in sa) + sum(r["cpu_s"] for r in jl(OUT / "forks.jsonl") if r["action"] == "replay"), 1),
                    "teacher": round(sum(r["cpu_teacher_s"] for r in sa), 1),
                    "verify": round(sum(r["cpu_verify_s"] for r in sa), 1),
                    "forks": round(sum(r["cpu_s"] for r in fk), 1), "total": round(spent(), 1)}}
    sts = [st for _, st, _ in rows]
    summ["states_with_triples"] = sum(1 for s in sts if s["triples"])
    summ["states_lt2_partners"] = sum(1 for s in sts if not s["triples"])
    summ["first_list_singleton"] = sum(1 for s in sts if s["nalt"][str(s["order"][0])] == 1)
    summ["distinct_hist"] = {}
    for s in sts:
        summ["distinct_hist"][s["n_distinct"]] = summ["distinct_hist"].get(s["n_distinct"], 0) + 1
    summ["distinct_total"] = sum(s["n_distinct"] for s in sts)
    summ["u7_equivalent"] = {str(k): sum(1 for s in sts if s["u7_equivalent"] is k) for k in (True, False, None)}
    summ["not_optimal_triples"] = sum(1 for s in sts for t in s["triples"] if not t["optimal"])
    summ["u7_action_is_anchor"] = sum(1 for s in sts if s["triples"] and s["triples"][s["choice"]["u7"]]["first_is_anchor"])
    summ["fork_missing"] = sum(1 for _, s, r in rows for a in s["actions"] if a not in r)
    summ["fork_invalid"] = sum(1 for r in fk if not r["verified"])
    # local (fixed-list) teacher statistics
    loc = {}
    for rule in rg.RULES:
        ch = [s for s in sts if rule in s["choice"]]
        loc[rule] = {"states": len(ch),
                     "changes_u7_action": sum(1 for s in ch if s["triples"][s["choice"][rule]]["action"] != s["triples"][s["choice"]["u7"]]["action"]),
                     "changes_u7_partners": sum(1 for s in ch if s["choice"][rule] != s["choice"]["u7"]),
                     "sum_local_savings": sum(s["triples"][s["choice"][rule]]["local_savings"] for s in ch)}
    summ["local"] = loc
    summ["pin_minus_free_pos"] = sum(1 for s in sts for t in s["triples"] if t.get("pin_minus_free", 0) > 0)
    summ["pin_minus_free_triples"] = sum(1 for s in sts for t in s["triples"] if "pin_minus_free" in t)
    # physical outcomes per rule vs u7 (paired, aggregated per puzzle)
    comp = {}
    for rule in ("pairaff", "random", "teacher", "pairaff_i", "hindsight"):
        per = {}
        cov = miss = changed = 0
        for rec, st, res in rows:
            if not st["triples"]:
                continue
            ua = st["triples"][st["choice"]["u7"]]["action"]
            if rule == "hindsight":
                avail = [a for a in st["actions"] if a in res and res[a][0] is not None]
                if ua not in res or not avail:
                    miss += 1
                    continue
                ra = min(avail, key=lambda a: (res[a][0], a != ua))
            else:
                ra = st["triples"][st["choice"][rule]]["action"]
            if ra not in res or ua not in res or res[ra][0] is None or res[ua][0] is None:
                miss += 1
                continue
            cov += 1
            changed += ra != ua
            d = per.setdefault(rec["puzzle"], [0, 0, 0])
            d[0] += res[ua][0] - res[ra][0]                 # physical saving (positive = rule better)
            d[1] += res[ua][1] - res[ra][1]                 # virtual saving
            d[2] += ra != ua
        dl = {k: v[0] for k, v in per.items()}
        vl = {k: v[1] for k, v in per.items()}
        w = sum(1 for v in dl.values() if v > 0)
        l = sum(1 for v in dl.values() if v < 0)
        acts = sum(1 for k, v in per.items() if v[2] > 0)
        lw = max(dl.items(), key=lambda kv: kv[1]) if dl else None
        ll = min(dl.items(), key=lambda kv: kv[1]) if dl else None
        tot = sum(dl.values())
        comp[rule] = {"states_covered": cov, "states_missing": miss, "states_action_changed": changed,
                      "puzzles": len(per), "puzzles_action_changed": acts, "W": w, "T": len(per) - w - l, "L": l,
                      "phys_saving_total": tot, "virt_saving_total": sum(vl.values()),
                      "alloc_overhead_delta": sum(vl.values()) - tot,
                      "largest_win": lw, "largest_loss": ll,
                      "saving_drop_largest_win": None if lw is None else tot - max(lw[1], 0),
                      "boot95": boot(list(dl.values())), "per_puzzle": dl}
    summ["vs_u7"] = comp
    # group level: alternative triples (not U7's own) that change the committed action, and their outcome
    g = {"alt_triples": 0, "change_action": 0, "improve": 0, "tie": 0, "worsen": 0, "unforked": 0}
    for rec, st, res in rows:
        if not st["triples"]:
            continue
        ua = st["triples"][st["choice"]["u7"]]["action"]
        for x, t in enumerate(st["triples"]):
            if x == st["choice"]["u7"]:
                continue
            g["alt_triples"] += 1
            if t["action"] == ua:
                continue
            g["change_action"] += 1
            if t["action"] not in res or ua not in res:
                g["unforked"] += 1
                continue
            d = res[ua][0] - res[t["action"]][0]
            g["improve" if d > 0 else "worsen" if d < 0 else "tie"] += 1
    summ["groups"] = g
    pr = comp[rg.PRIMARY]
    summ["gate"] = {"rule": rg.PRIMARY, "puzzles_action_changed": pr["puzzles_action_changed"],
                    "puzzles_improved": pr["W"], "saving_drop_largest_win": pr["saving_drop_largest_win"],
                    # predeclared: actionable = the rule's action differs from U7's AND the puzzle's net verified
                    # physical length improves; need >= 5 such training puzzles and a positive total after
                    # dropping the largest winning puzzle.
                    "pass": pr["W"] >= 5 and (pr["saving_drop_largest_win"] or 0) > 0}
    # online time charge of the primary rule vs U7's own window at the state
    summ["time_charge"] = time_charge(sa)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, default=str) + "\n")
    print(json.dumps(summ, indent=1, default=str))


def time_charge(sa):
    """Measured per-state teacher CPU (all lists + all selections) as the upper charge of the rule; U7's own
    window cost is approximated by 3/6 of the list time plus one triple selection."""
    per_state = [s["cpu_s"] + s["cpu_lists_s"] for r in sa for s in r["states"]]
    lists = [s["cpu_lists_s"] for r in sa for s in r["states"]]
    extrap = []
    for r in sa:
        mean = sum(s["cpu_s"] + s["cpu_lists_s"] for s in r["states"]) / max(1, len(r["states"]))
        extrap.append({"puzzle": r["puzzle"], "rule_all_rounds_s": round(mean * r["D"], 2),
                       "anchor_construct_s": r["anchor_cpu_s"]})
    return {"state_mean_s": round(sum(per_state) / max(1, len(per_state)), 3),
            "state_max_s": round(max(per_state, default=0), 3),
            "lists_mean_s": round(sum(lists) / max(1, len(lists)), 3),
            "extrapolated_sum_s": round(sum(e["rule_all_rounds_s"] for e in extrap), 1),
            "anchor_construct_sum_s": round(sum(e["anchor_construct_s"] for e in extrap), 1)}


def rows_cmd(args):
    m = json.loads(Path(args.manifest).read_text())
    mh = m["manifest_hash"]
    out = []
    for rec, st, res in outcome_table():
        if not st["triples"]:
            continue
        i = st["order"][0]
        cand = rm.chash({"order": st["order"], "lists": st["lists_hash"], "pairs": [t["partners"] for t in st["triples"]]})
        Ci = st["single"][str(i)]["cost"]
        for t in st["triples"]:
            j, k = t["partners"]
            val = -t["local_savings"]           # cost units: joint - sum of standalone minima (lower is better)
            ok = t["optimal"]
            x = st["triples"].index(t)
            feats = rg.triple_features(st, x)
            out.append(rm.make_row(manifest=mh, puzzle=rec["puzzle"], split="train", policy="anchor", iteration=0,
                                   state=st["state"], task="group", action=rm.chash({"partners": [j, k]}),
                                   candidates=cand, witness=t["action"], features=feats, teacher="R4",
                                   scope="fixed_lists", units="joint_minus_standalone_writes",
                                   base=rg.triple_base(x),
                                   lb=val if ok else None, ub=val, status="optimal" if ok else "unknown",
                                   continuation="none", cpu_s=round(st["cpu_s"] + st["cpu_lists_s"], 4), seed=0,
                                   verified=bool(st["u7_equivalent"]), partners=[j, k], first_target=i,
                                   pin_minus_free=t.get("pin_minus_free"),
                                   rules=[r for r, x in st["choice"].items() if st["triples"][x] is t]))
        acts = list(st["actions"])
        acand = rm.chash(acts)
        fk = {r["action"]: r for r in jl(OUT / "forks.jsonl") if r.get("state") == st["state"] and r["puzzle"] == rec["puzzle"]}
        for a in acts:
            if a not in res:
                continue
            phys, virt, src = res[a]
            info = st["actions"][a]
            rules = [r for r, x in st["choice"].items() if st["triples"][x]["action"] == a]
            xa = min(info["triples"])                     # lowest-base triple committing this action
            ua = st["triples"][st["choice"]["u7"]]["action"]
            for units, v in (("physical_len", phys), ("virtual_len", virt)):
                out.append(rm.make_row(manifest=mh, puzzle=rec["puzzle"], split="train", policy="anchor",
                                       iteration=0, state=st["state"], task="group", action=a, candidates=acand,
                                       witness=fk[a]["program_sha"] if a in fk else "r0_states:anchor",
                                       features=rg.triple_features(st, xa),
                                       base=0 if a == ua else 1 + xa, first_is_anchor=info["first_is_anchor"],
                                       n_triples=len(info["triples"]),
                                       teacher="R4", scope="rollout", units=units, lb=None, ub=v,
                                       status="observed" if v is not None else "invalid", continuation=CONT,
                                       cpu_s=fk[a]["cpu_s"] if a in fk else rec["anchor_cpu_s"], seed=0,
                                       verified=v is not None, source=src, rules=rules))
    path = OUT / "rank_groups_rows_v1.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in out))
    for r in rm.read_rows(path):
        pass
    print(path, len(out), hashlib.sha256(path.read_bytes()).hexdigest())
    if args.publish:
        dst = Path("/home/user/wt2/exchange/rank_groups_rows_v1.jsonl")
        tmp = dst.with_suffix(".jsonl.tmp")
        tmp.write_bytes(path.read_bytes())
        os.replace(tmp, dst)
        h = hashlib.sha256(dst.read_bytes()).hexdigest()
        Path(str(dst) + ".sha256").write_text(f"{h}  {dst.name}\n")
        print("published", dst, h)
        fz = Path("/home/user/wt2/exchange/rank_groups_features_v1.json")
        fz.write_text(json.dumps({"names": list(rg.FEATURES), "base": "fixed_lists rows: triple index in price-order "
                                  "combinations (0 = U7 next-two control); rollout rows: 0 for U7's action, else 1 + "
                                  "lowest triple index committing it. Lower wins.",
                                  "rollout_features": "features of the lowest-index triple committing that action",
                                  "online": "santa.rank_groups.candidates(dec)"}, indent=1) + "\n")


def smoke_cmd(_):
    sh = [(4, "*", 2, 2), (16, "*", 4, 4)]
    plans = {17: [[(10, "*", 2, 5), (17, "+", 10, 7)], sh + [(17, "+", 16, 1)]], 14: [[(14, "*", 2, 7)]],
             18: [[(9, "+", 2, 7), (18, "*", 9, 2)], sh + [(18, "+", 16, 2)]],
             23: [[(25, "*", 5, 5), (23, "-", 25, 2)], sh + [(23, "+", 16, 7)]]}
    pool, puz = rg.toy_pool((1, 2, 5, 7), 10**6, plans)
    r = rg.group_eval(pool, puz, [17, 14, 18, 23], rg.toy_lists(plans), state="toy")
    print("synthetic", {k: r["triples"][v]["partners"] for k, v in r["choice"].items()}, "distinct", r["n_distinct"])
    p = next(x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.family == "tiny")
    seen = []
    rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(d.index))
    print(p.id, "decision rounds", len(seen))
    for d in rm.pilot_state_indices(len(seen))[:1]:
        snap = rm.snapshot_at(p, d)
        dec = snap["dec"]
        res = rg.evaluate_state(snap["pool"], p, dec.t, dec.steps, dec.prices, snap["state"])
        print("state", snap["state"], "order", res["order"], "distinct", res["n_distinct"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, f in (("stagea", stagea), ("forks", forks), ("report", report), ("rows", rows_cmd)):
        s = sub.add_parser(name)
        s.add_argument("--manifest", default="/home/user/wt2/rank_manifest.json")
        s.add_argument("--ids", default="")
        s.add_argument("--verify-anchor", action="store_true", help="forks: also fork anchor actions (check r0)")
        s.add_argument("--publish", action="store_true", help="rows: publish to the exchange with sha256")
        s.set_defaults(f=f)
    k = sub.add_parser("smoke")
    k.set_defaults(f=smoke_cmd)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
