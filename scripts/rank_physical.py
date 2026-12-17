"""R5 allocation teacher (rank_physical): physical consequences of construction decisions on the pilot.

Subcommands (all resumable; append JSONL under submissions/rank_physical/; CPU = process time, charged to a ledger):

  smoke                     deterministic seconds-long check on one tiny puzzle (no ledger)
  fixed  [--ids a,b]        step 1, fixed DAG: anchor K=128 (+ snapshots at the manifest's sampled decisions,
                            hashes checked against r0_states.jsonl), U7-exact K=128, anchor K=96; squeeze reports
  forks  [--ids a,b]        step 2: candidate actions at each snapshot (anchor, U7-exact, alt1, alt2, deduplicated),
                            non-anchor ones completed with the anchor continuation (nalt=1), squeezed, checked;
                            schema rows -> rows.jsonl
  u96    [--ids a,b]        U7-exact at K=96 (needed for the `both` control on the U7 arm)
  stress                    frozen stress screen over train_pool (non-pilot): anchor K=128 squeeze, see doc
  pilot                     fixed -> stress -> forks (cap 1450 s) -> u96 (cap 1790 s), the order actually used
  report [--out-json F] [--publish]   markdown tables to stdout; --publish copies rows to the exchange (+ .sha256)

Every timed command:  OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src \
    flock /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_physical.py <cmd> ...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import random
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_manifest as rm  # noqa: E402
from santa import rank_physical as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

OUT = Path(os.environ.get("RP_OUT", ROOT / "submissions" / "rank_physical"))
MANIFEST = Path("/home/user/wt2/rank_manifest.json")
R0 = Path("/home/user/wt2/exchange/r0_states.jsonl")
EXCH = Path("/home/user/wt2/exchange")
CAP_S = 1800.0
STRESS_CAP_S = 240.0
FAM_ORDER = ("independent", "mixed", "multiplicative", "shared")


def man():
    return json.loads(MANIFEST.read_text())


def puzzles():
    return {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}


def interleaved(ids, P):
    """Frozen spend order: round-robin over families, manifest order within a family."""
    by = {f: [i for i in ids if P[i].family == f] for f in FAM_ORDER}
    out = []
    while any(by.values()):
        for f in FAM_ORDER:
            if by[f]:
                out.append(by[f].pop(0))
    return out


def jl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in open(path) if l.strip()]


def append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


LEDGER = Path(os.environ.get("RP_LEDGER", ROOT / "submissions" / "rank_physical" / "ledger.jsonl"))


def spent():
    return sum(r["cpu_s"] for r in jl(LEDGER))


def charge(phase, pid, cpu, what=""):
    append(LEDGER, {"phase": phase, "puzzle": pid, "what": what, "cpu_s": round(cpu, 3),
                                  "core": sorted(os.sched_getaffinity(0)), "t": time.time()})


def psha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()[:16]


def summary(rep, pool):
    r = {k: rep[k] for k in ("defs", "closure", "exact_fit", "fit_order", "peaks", "peak_min", "physical",
                             "extra", "rebuilds", "valid")}
    r["virtual"] = len(pool.defs)
    r["prog"] = psha(rep["prog"]) if rep["prog"] else None
    return r


def budget_ok(need, cap):
    s = spent()
    if s + need > cap:
        print(f"budget: spent {s:.1f}s, need ~{need:.0f}s, cap {cap:.0f}s -> stop", flush=True)
        return False
    return True


# ------------------------------------------------------------------------------------------------- fixed
def fixed(args):
    m, P = man(), puzzles()
    r0 = {r["puzzle"]: r for r in jl(R0)}
    ids = args.ids.split(",") if args.ids else interleaved(m["splits"]["pilot_train"], P)
    done = {r["puzzle"] for r in jl(OUT / "fixed.jsonl")}
    for pid in ids:
        if pid in done:
            continue
        p = P[pid]
        if pid not in r0:
            if pid in m["splits"]["pilot_train"]:
                print(pid, "not in r0_states yet; skip", flush=True)
                continue
            # non-pilot (stress-selected / development): derive the sampled indices with one extra pass, charged
            t0 = time.process_time()
            seen = []
            rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(rm.state_hash(d.pool, d.rem)))
            idx = rm.pilot_state_indices(len(seen))
            charge("fixed", pid, time.process_time() - t0, "index pass (non-pilot)")
            r0[pid] = {"indices": idx, "states": [seen[i] for i in idx], "cpu_s": time.process_time() - t0}
        est = 4 * r0[pid]["cpu_s"] + 5
        if not budget_ok(est, args.cap):
            break
        s0 = r0[pid]
        want = set(s0["indices"])
        snaps = {}

        def hook(d):
            if d.index in want:
                sn = d.snapshot()
                dec = rm.Decision(d.index, sn["pool"], sn["rem"], d.t, d.steps, d.c, list(d.prices), d.puzzle,
                                  dict(d.params))
                snaps[d.index] = {"pool": sn["pool"], "rem": sn["rem"], "dec": dec, "index": d.index,
                                  "state": sn["state"]}
        rec = {"puzzle": pid, "family": p.family, "manifest": m["manifest_hash"], "arms": {}}
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=hook)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("fixed", pid, c, "anchor128+snapshots+squeeze")
        hashes = [snaps[i]["state"] for i in s0["indices"]]
        rec["snap_hash_ok"] = hashes == s0["states"]
        rec["arms"]["anchor128"] = dict(summary(rep, pool), cpu_s=round(c, 3))
        (OUT / "snaps").mkdir(parents=True, exist_ok=True)
        with open(OUT / "snaps" / f"{pid}.pkl", "wb") as fh:
            pickle.dump({"snaps": snaps, "anchor_prog": rep["prog"]}, fh)
        for arm, kw in (("u7_128", dict(K=128, nalt=8, mode="exact", window=3)), ("anchor96", dict(K=96, nalt=1))):
            t0 = time.process_time()
            pool, _, _ = rm.run_loop(p, **kw)
            rep = rp.squeeze_report(p, pool.defs, pool.pos)
            c = time.process_time() - t0
            charge("fixed", pid, c, arm)
            rec["arms"][arm] = dict(summary(rep, pool), cpu_s=round(c, 3))
        append(OUT / "fixed.jsonl", rec)
        a = rec["arms"]
        print(pid, rec["snap_hash_ok"], {k: (v["closure"], v["physical"], v["exact_fit"], v["peak_min"], v["cpu_s"])
                                         for k, v in a.items()}, f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- forks
def forks(args):
    m, P = man(), puzzles()
    fx = {r["puzzle"]: r for r in jl(OUT / "fixed.jsonl")}
    ids = args.ids.split(",") if args.ids else interleaved(m["splits"]["pilot_train"], P)
    if not args.stress:
        assert all(i in m["splits"]["pilot_train"] for i in ids), "non-pilot ids need --stress and a separate RP_OUT"
    done = {(r["puzzle"], r["decision"]) for r in jl(OUT / "forks.jsonl")}
    for pid in ids:
        if pid not in fx:
            continue
        p = P[pid]
        with open(OUT / "snaps" / f"{pid}.pkl", "rb") as fh:
            blob = pickle.load(fh)
        anc = fx[pid]["arms"]["anchor128"]
        for d in sorted(blob["snaps"]):
            if (pid, d) in done:
                continue
            if not budget_ok(0.6 * anc["cpu_s"] * 3 + 3, args.cap):
                return
            sn = blob["snaps"][d]
            t0 = time.process_time()
            cands, info = rp.candidate_actions(sn["dec"])
            feats = {name: rp.features(p, sn["pool"], sn["rem"], ad) for name, _, ad in cands}
            c_gen = time.process_time() - t0
            charge("forks", pid, c_gen, f"d{d} candidates+features")
            cand_hash = rm.candidates_hash([ad for _, _, ad in cands])
            outs = {"anchor": dict(anc, cpu_s=0.0, reused="anchor128 (zero-intervention fork == full anchor)")}
            for name, forced, ad in cands[1:]:
                t0 = time.process_time()
                pool = rm.continue_from(p, sn, forced=forced, K=128, nalt=1)
                rep = rp.squeeze_report(p, pool.defs, pool.pos)
                c = time.process_time() - t0
                charge("forks", pid, c, f"d{d} {name}")
                outs[name] = dict(summary(rep, pool), cpu_s=round(c, 3))
            rec = {"puzzle": pid, "decision": d, "state": sn["state"], "candidates": cand_hash,
                   "alias": info["alias"], "select": {k: v for k, v in info.items() if k != "alias"},
                   "cand_cpu_s": round(c_gen, 3), "actions": {}}
            for name, forced, ad in cands:
                rec["actions"][name] = {"action": rm.chash(ad), "local_writes": len(ad), "features": feats[name],
                                        "outcome": outs[name]}
            rec["rules"] = {"VR": rp.virtual_choice([(n, feats[n]) for n, _, _ in cands]),
                            "PR": rp.pressure_choice([(n, feats[n]) for n, _, _ in cands]),
                            "U7": info["alias"]["u7"]}
            append(OUT / "forks.jsonl", rec)
            for slot, (name, forced, ad) in enumerate(cands):
                o = outs[name]
                status = "observed" if o["valid"] else "invalid"
                row = rm.make_row(
                    manifest=m["manifest_hash"], puzzle=pid, split="train", policy="anchor", iteration=0,
                    state=sn["state"], task="physical", action=rm.chash(ad), candidates=cand_hash,
                    witness=f"rank_physical/forks.jsonl#{pid}:{d}:{name}:prog={o['prog']}",
                    features=[feats[name][k] for k in rp.FEATURE_NAMES], teacher="R5", scope="rollout",
                    units="physical_len", lb=None, ub=o["physical"] if o["valid"] else None, status=status,
                    continuation="anchor", cpu_s=o["cpu_s"], seed=0, verified=bool(o["valid"]))
                row.update(base=float(slot), feature_names=list(rp.FEATURE_NAMES), action_name=name, decision=d,
                           labels={k: o[k] for k in ("closure", "exact_fit", "physical", "extra", "rebuilds",
                                                     "peak_min", "virtual", "defs")},
                           local_writes=len(ad), stress_selected=bool(args.stress))
                append(OUT / ("rows_stress.jsonl" if args.stress else "rows.jsonl"), row)
            print(pid, d, {n: (rec["actions"][n]["local_writes"], outs[n]["closure"], outs[n]["physical"],
                               outs[n]["exact_fit"]) for n in outs}, rec["rules"], f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- u96
def u96(args):
    m, P = man(), puzzles()
    fx = {r["puzzle"]: r for r in jl(OUT / "fixed.jsonl")}
    ids = args.ids.split(",") if args.ids else [i for i in interleaved(m["splits"]["pilot_train"], P) if i in fx]
    done = {r["puzzle"] for r in jl(OUT / "u96.jsonl")}
    for pid in ids:
        if pid in done or pid not in fx:
            continue
        if not budget_ok(fx[pid]["arms"]["u7_128"]["cpu_s"] + 2, args.cap):
            break
        p = P[pid]
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=96, nalt=8, mode="exact", window=3)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("u96", pid, c, "u7_96")
        append(OUT / "u96.jsonl", {"puzzle": pid, "u7_96": dict(summary(rep, pool), cpu_s=round(c, 3))})
        print(pid, rep["closure"], rep["physical"], rep["exact_fit"], round(c, 2), f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- stress
def stress(args):
    """Frozen screen: train_pool minus pilot_train/pilot_val, ordered by (max target bit length desc,
    sha256('rank-r5-stress:'+id)); anchor K=128 + squeeze until STRESS_CAP_S of screen CPU is spent."""
    m, P = man(), puzzles()
    s = m["splits"]
    excl = set(s["pilot_train"]) | set(s["pilot_val"])
    pool_ids = [i for i in s["train_pool"] if i not in excl]
    order = sorted(pool_ids, key=lambda i: (-max(P[i].targets).bit_length(),
                                            hashlib.sha256(("rank-r5-stress:" + i).encode()).hexdigest()))
    done = {r["puzzle"] for r in jl(OUT / "stress.jsonl")}
    used = sum(r["cpu_s"] for r in jl(OUT / "stress.jsonl"))
    for pid in order:
        if pid in done:
            continue
        if used >= args.stress_cap or not budget_ok(20, args.cap):
            break
        p = P[pid]
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("stress", pid, c, "anchor128 screen")
        used += c
        append(OUT / "stress.jsonl", {"puzzle": pid, "family": p.family, "bits": max(p.targets).bit_length(),
                                      "anchor128": summary(rep, pool), "cpu_s": round(c, 3)})
        print(pid, p.family, rep["closure"], rep["physical"], rep["exact_fit"], rep["peak_min"], round(c, 2),
              f"screen={used:.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- report
def boot(deltas, n=10000, seed=0):
    if not deltas:
        return (None, None)
    rng = random.Random(seed)
    k = len(deltas)
    s = sorted(sum(rng.choice(deltas) for _ in range(k)) for _ in range(n))
    return (s[int(0.025 * n)], s[int(0.975 * n) - 1])


def wtl(d):
    return sum(x < 0 for x in d), sum(x == 0 for x in d), sum(x > 0 for x in d)


def retry(a128, a96, rule):
    """(chosen physical, cpu, used96, valid) for one arm under a retry control."""
    p128 = a128["physical"] if a128["valid"] else None
    cpu = a128["cpu_s"]
    fire = {"K128": False, "cond96": not a128["exact_fit"], "both": True,
            "P46": (not a128["exact_fit"]) or (a128["peak_min"] is not None and a128["peak_min"] >= 46)}[rule]
    if not fire:
        return p128, cpu, False
    if a96 is None:
        return None, None, None                              # missing coverage
    cpu += a96["cpu_s"]
    p96 = a96["physical"] if a96["valid"] else None
    cands = [x for x in (p128, p96) if x is not None]
    best = min(cands) if cands else None
    return best, cpu, (p96 is not None and (p128 is None or p96 < p128))


def report_main(argv=None):
    ap = argparse.ArgumentParser(description="R5 report: markdown tables to stdout; --out-json summary; --publish copies rows to the exchange", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-json", default="")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args(argv)
    fx = jl(OUT / "fixed.jsonl")
    u96 = {r["puzzle"]: r["u7_96"] for r in jl(OUT / "u96.jsonl")}
    fk = jl(OUT / "forks.jsonl")
    led = jl(OUT / "ledger.jsonl")
    st = jl(OUT / "stress.jsonl")
    S = {}
    P = print

    # ---------------- fixed DAG
    P("## Step 1: fixed completed DAG (pilot_train)\n")
    P(f"Puzzles: {len(fx)}; snapshot hashes match r0_states: {sum(r['snap_hash_ok'] is True for r in fx)}/{len(fx)}\n")
    P("| Arm | n | sum len(defs) | sum closure | sum physical | sum extra writes | non-exact | rebuilds | "
      "peak live min/median/max | CPU s |")
    P("|---|---|---|---|---|---|---|---|---|---|")
    arms = {"anchor128": {r["puzzle"]: r["arms"]["anchor128"] for r in fx},
            "u7_128": {r["puzzle"]: r["arms"]["u7_128"] for r in fx},
            "anchor96": {r["puzzle"]: r["arms"]["anchor96"] for r in fx},
            "u7_96": u96}
    for name, d in arms.items():
        v = list(d.values())
        if not v:
            P(f"| {name} | 0 | missing | | | | | | | |")
            continue
        pk = sorted(x["peak_min"] for x in v if x["peak_min"] is not None)
        P(f"| {name} | {len(v)} | {sum(x['virtual'] for x in v)} | {sum(x['closure'] for x in v)} | "
          f"{sum(x['physical'] for x in v if x['valid'])} | {sum(x['extra'] for x in v if x['valid'])} | "
          f"{sum(not x['exact_fit'] for x in v)} | {sum(x['rebuilds'] or 0 for x in v)} | "
          f"{pk[0]}/{pk[len(pk)//2]}/{pk[-1]} | {sum(x['cpu_s'] for x in v):.1f} |")
        S[f"fixed_{name}"] = {"n": len(v), "closure": sum(x["closure"] for x in v),
                              "physical": sum(x["physical"] for x in v if x["valid"]),
                              "nonexact": sum(not x["exact_fit"] for x in v), "peak_max": pk[-1],
                              "invalid": sum(not x["valid"] for x in v)}
    P("\nPer puzzle (closure/physical, peak live):\n")
    P("| puzzle | family | anchor128 | u7_128 | anchor96 | u7_96 |")
    P("|---|---|---|---|---|---|")
    for r in fx:
        pid = r["puzzle"]
        cells = []
        for name in arms:
            x = arms[name].get(pid)
            cells.append("-" if x is None else f"{x['closure']}/{x['physical']} ({x['peak_min']}){'' if x['exact_fit'] else ' NX'}")
        P(f"| {pid} | {r['family']} | " + " | ".join(cells) + " |")

    # ---------------- retry controls, U7 vs anchor
    P("\n## Retry controls (whole programs; U7-exact vs anchor, paired by puzzle)\n")
    P("| Control | puzzles | anchor sum | U7 sum | U7 - anchor | W/T/L (U7 vs anchor) | 95% CI (sum delta) | "
      "anchor CPU | U7 CPU | 96 runs (anchor/U7) |")
    P("|---|---|---|---|---|---|---|---|---|---|")
    S["retry"] = {}
    common = {r["puzzle"] for r in fx if r["puzzle"] in u96}
    for rule in ("K128", "cond96", "P46", "both", "K128@common", "cond96@common", "P46@common", "both@common"):
        sub = rule.endswith("@common")
        rule_name, rule = rule, rule.split("@")[0]
        dl, sa, su, ca, cu, n96a, n96u, miss = [], 0, 0, 0.0, 0.0, 0, 0, 0
        for r in fx:
            if sub and r["puzzle"] not in common:
                continue
            pid = r["puzzle"]
            A = retry(r["arms"]["anchor128"], r["arms"]["anchor96"], rule)
            U = retry(r["arms"]["u7_128"], u96.get(pid), rule)
            if A[0] is None or U[0] is None:
                miss += 1
                continue
            dl.append(U[0] - A[0])
            sa += A[0]; su += U[0]; ca += A[1]; cu += U[1]
            fire = rule == "both" or (rule == "cond96" and not r["arms"]["anchor128"]["exact_fit"])
            n96a += rule in ("both",) or (rule == "cond96" and not r["arms"]["anchor128"]["exact_fit"]) or \
                (rule == "P46" and (not r["arms"]["anchor128"]["exact_fit"] or r["arms"]["anchor128"]["peak_min"] >= 46))
            n96u += rule in ("both",) or (rule == "cond96" and not r["arms"]["u7_128"]["exact_fit"]) or \
                (rule == "P46" and (not r["arms"]["u7_128"]["exact_fit"] or r["arms"]["u7_128"]["peak_min"] >= 46))
        lo, hi = boot(dl)
        w, t, l = wtl(dl)
        P(f"| {rule_name} | {len(dl)} (missing {miss}) | {sa} | {su} | {su - sa:+d} | {w}/{t}/{l} | [{lo}, {hi}] | "
          f"{ca:.1f} | {cu:.1f} | {n96a}/{n96u} |")
        S["retry"][rule_name] = {"n": len(dl), "missing": miss, "anchor": sa, "u7": su, "delta": su - sa,
                            "wtl": [w, t, l], "ci": [lo, hi], "cpu_anchor": round(ca, 1), "cpu_u7": round(cu, 1)}
    P("\nWidth effect alone (anchor128 vs anchor96, both exact squeezes unless marked), per puzzle physical delta 96-128:")
    wd = [r["arms"]["anchor96"]["physical"] - r["arms"]["anchor128"]["physical"] for r in fx]
    cd = [r["arms"]["anchor96"]["closure"] - r["arms"]["anchor128"]["closure"] for r in fx]
    P(f"sum physical delta {sum(wd):+d}, sum closure delta {sum(cd):+d}, W/T/L(96 better) {wtl(wd)}, "
      f"allocation part {sum(wd) - sum(cd):+d}\n")
    S["width_anchor"] = {"phys": sum(wd), "closure": sum(cd), "wtl": wtl(wd)}

    # ---------------- forks
    P("## Step 2-3: forks from identical snapshots (anchor continuation)\n")
    nst = len(fk)
    npz = len({r["puzzle"] for r in fk})
    ndist = [len(r["actions"]) for r in fk]
    P(f"States: {nst} on {npz} puzzles; distinct actions per state: "
      f"{sum(ndist)} total, histogram {dict(sorted({k: ndist.count(k) for k in set(ndist)}.items()))}; "
      f"U7 deviates from anchor at {sum(r['alias']['u7'] != 'anchor' for r in fk)} states.\n")
    pairs = rev = rev_tie = tie_broken = nonexact = invalid = 0
    dag_only = alloc_part = 0
    for r in fk:
        acts = r["actions"]
        names = list(acts)
        for x in names:
            o = acts[x]["outcome"]
            nonexact += o["exact_fit"] is False
            invalid += not o["valid"]
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                oi, oj = acts[names[i]]["outcome"], acts[names[j]]["outcome"]
                if not (oi["valid"] and oj["valid"]):
                    continue
                pairs += 1
                # completed virtual (closure) ranking vs physical ranking
                vc = (oi["closure"] > oj["closure"]) - (oi["closure"] < oj["closure"])
                pc = (oi["physical"] > oj["physical"]) - (oi["physical"] < oj["physical"])
                if vc != 0 and pc != 0 and vc != pc:
                    rev += 1
                if vc != 0 and pc == 0:
                    rev_tie += 1
                if vc == 0 and pc != 0:
                    tie_broken += 1
    P(f"Fork outcomes: {sum(ndist)} actions, non-exact squeezes {nonexact}, invalid {invalid}. "
      f"Completed-closure vs physical over {pairs} same-state pairs: strict reversals {rev}, "
      f"closure-different-but-physical-tie {rev_tie}, closure ties broken by allocation {tie_broken}.\n")
    # local-writes ranking vs physical
    lpairs = lrev = 0
    for r in fk:
        acts = r["actions"]
        names = list(acts)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                ai, aj = acts[names[i]], acts[names[j]]
                if not (ai["outcome"]["valid"] and aj["outcome"]["valid"]):
                    continue
                if ai["local_writes"] == aj["local_writes"]:
                    continue
                lpairs += 1
                better_local = ai if ai["local_writes"] < aj["local_writes"] else aj
                worse_local = aj if better_local is ai else ai
                lrev += better_local["outcome"]["physical"] > worse_local["outcome"]["physical"]
    P(f"Local new-writes ranking: {lpairs} pairs with different local writes; lower local writes loses physically in "
      f"{lrev} ({(lrev / lpairs * 100 if lpairs else 0):.0f}%).\n")
    S["forks"] = {"states": nst, "puzzles": npz, "actions": sum(ndist), "nonexact": nonexact, "invalid": invalid,
                  "closure_pairs": pairs, "strict_rev": rev, "tie_broken_by_alloc": tie_broken,
                  "local_pairs": lpairs, "local_rev": lrev}

    # local writes vs completed closure (pure DAG effect of the fork)
    dpairs = drev = 0
    for r in fk:
        acts = r["actions"]
        names = list(acts)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                ai, aj = acts[names[i]], acts[names[j]]
                if ai["local_writes"] == aj["local_writes"] or not (ai["outcome"]["valid"] and aj["outcome"]["valid"]):
                    continue
                lo_, hi_ = (ai, aj) if ai["local_writes"] < aj["local_writes"] else (aj, ai)
                drev += lo_["outcome"]["closure"] > hi_["outcome"]["closure"]
                dpairs += 1
    P(f"Of those, lower local writes ends with a larger completed closure (DAG reversal, no allocation involved) in "
      f"{drev}/{dpairs}.\n")
    S["forks"].update(dag_pairs=dpairs, dag_rev=drev)
    P("Non-exact fork outcomes (fixed anchor continuation; Δ vs the anchor action at the same state):\n")
    P("| puzzle | decision | action | local writes (anchor) | closure Δ | physical Δ | extra writes | rebuilds | peak live |")
    P("|---|---|---|---|---|---|---|---|---|")
    nx = []
    for r in fk:
        anc = r["actions"]["anchor"]
        for n, x in r["actions"].items():
            o = x["outcome"]
            if o["exact_fit"] is False:
                nx.append((r["puzzle"], r["decision"], n, o["closure"] - anc["outcome"]["closure"],
                           o["physical"] - anc["outcome"]["physical"], o["extra"]))
                P(f"| {r['puzzle']} | {r['decision']} | {n} | {x['local_writes']} ({anc['local_writes']}) | "
                  f"{o['closure'] - anc['outcome']['closure']:+d} | {o['physical'] - anc['outcome']['physical']:+d} | "
                  f"{o['extra']} | {o['rebuilds']} | {o['peak_min']} |")
    S["forks"]["nonexact_list"] = nx
    P("")
    # cross-fitted (leave-one-puzzle-out) linear pairwise probe on pre-decision features (plan: allowed when only
    # hindsight wins; out-of-fold decisions judged on physical outcomes)
    try:
        import numpy as np
        names = None
        data = []
        for r in fk:
            acts = r["actions"]
            if names is None:
                names = list(next(iter(acts.values()))["features"])
            data.append((r["puzzle"], [(n, [float(acts[n]["features"][k]) for k in names],
                                        acts[n]["outcome"]["physical"] if acts[n]["outcome"]["valid"] else None)
                                       for n in acts]))
        puz = sorted({p for p, _ in data})
        X = np.array([f for _, c in data for _, f, _ in c])
        mu, sd = X.mean(0), X.std(0) + 1e-9
        per = {p: 0 for p in puz}
        chg = 0
        for hold in puz:
            D, Y = [], []
            for p, c in data:
                if p == hold:
                    continue
                for i in range(len(c)):
                    for j in range(len(c)):
                        if c[i][2] is not None and c[j][2] is not None and c[i][2] < c[j][2]:
                            D.append((np.array(c[j][1]) - np.array(c[i][1])) / sd)   # phi(j)-phi(i), i preferred
            if not D:
                continue
            D = np.array(D)
            w = np.zeros(D.shape[1])
            for _ in range(500):                     # L2-regularised logistic on score differences, lower wins
                z = D @ w
                g = -(D * (1 / (1 + np.exp(z)))[:, None]).mean(0) + 0.1 * w
                w -= 0.5 * g
            for p, c in data:
                if p != hold:
                    continue
                sc = [((np.array(f) - mu) / sd) @ w for _, f, _ in c]
                k = int(np.argmin(sc))
                if c[k][0] != "anchor":
                    chg += 1
                y = c[k][2] if c[k][2] is not None else 10**6
                per[p] += y - dict((n, ph) for n, _, ph in c)["anchor"]
        d = [per[p] for p in puz]
        w_, t_, l_ = wtl(d)
        win = min(puz, key=lambda p: per[p])
        wo = sum(d) - min(0, per[win])
        P(f"Cross-fitted linear probe (leave-one-puzzle-out, pre-decision features, pairwise logistic): "
          f"{chg} states changed, sum Δphysical {sum(d):+d} vs anchor action, W/T/L by puzzle {w_}/{t_}/{l_}, "
          f"95% CI {boot(d)}, without largest win {wo:+d}.\n")
        S["probe"] = {"changed": chg, "dphys": sum(d), "wtl": [w_, t_, l_], "ci": boot(d), "without_largest_win": wo,
                      "per_puzzle": per}
    except Exception as e:  # noqa: BLE001
        P(f"probe failed: {e}")

    P("### Rules vs the anchor action (paired; physical delta = closure delta + allocation delta; per puzzle sums)\n")
    P("| Rule | states changed | puzzles changed | sum Δphysical | of which Δclosure (DAG) | Δallocation | "
      "W/T/L by puzzle | 95% CI | largest win / loss (puzzle) | sum without largest win |")
    P("|---|---|---|---|---|---|---|---|---|---|")
    S["rules"] = {}
    puzzles = sorted({r["puzzle"] for r in fk})
    for rule in ("VR", "U7", "PR", "ORACLE"):
        per = {pid: [0, 0, 0] for pid in puzzles}     # dphys, dclos, changed states
        for r in fk:
            acts = r["actions"]
            anc = acts["anchor"]["outcome"]
            if rule == "ORACLE":
                ch = min((n for n in acts if acts[n]["outcome"]["valid"]),
                         key=lambda n: (acts[n]["outcome"]["physical"], n != "anchor"))
            else:
                ch = r["rules"][rule]
            o = acts[ch]["outcome"]
            if ch != "anchor":
                per[r["puzzle"]][2] += 1
            if not o["valid"]:
                per[r["puzzle"]][0] += 10**6
                continue
            per[r["puzzle"]][0] += o["physical"] - anc["physical"]
            per[r["puzzle"]][1] += o["closure"] - anc["closure"]
        d = [per[p][0] for p in puzzles]
        dc = [per[p][1] for p in puzzles]
        lo, hi = boot(d)
        w, t, l = wtl(d)
        nchg = sum(per[p][2] for p in puzzles)
        pchg = sum(per[p][0] != 0 for p in puzzles)
        win = min(puzzles, key=lambda p: per[p][0]) if puzzles else None
        loss = max(puzzles, key=lambda p: per[p][0]) if puzzles else None
        wo = sum(d) - (per[win][0] if win and per[win][0] < 0 else 0)
        name = rule + (" (hindsight; upper estimate)" if rule == "ORACLE" else "")
        P(f"| {name} | {nchg} | {pchg} | {sum(d):+d} | {sum(dc):+d} | {sum(d) - sum(dc):+d} | {w}/{t}/{l} | "
          f"[{lo}, {hi}] | {per[win][0] if win else ''} ({win}) / {per[loss][0] if loss else ''} ({loss}) | {wo:+d} |")
        S["rules"][rule] = {"states_changed": nchg, "puzzles_changed": pchg, "dphys": sum(d), "dclos": sum(dc),
                            "wtl": [w, t, l], "ci": [lo, hi], "without_largest_win": wo,
                            "per_puzzle": {p: per[p][:2] for p in puzzles}}
    # hindsight per state and best single fork per puzzle (forks of one puzzle are not independent)
    best_state = {}
    per_state = []
    for r in fk:
        acts = r["actions"]
        anc = acts["anchor"]["outcome"]["physical"]
        b = min(x["outcome"]["physical"] for x in acts.values() if x["outcome"]["valid"]) - anc
        per_state.append(b)
        best_state[r["puzzle"]] = min(best_state.get(r["puzzle"], 0), b)
    if per_state:
        bs = [best_state[p] for p in puzzles]
        P(f"\nHindsight per state: mean Δ {sum(per_state) / len(per_state):+.2f} over {len(per_state)} states "
          f"({sum(x < 0 for x in per_state)} states improvable); best single fork per puzzle: sum {sum(bs):+d} over "
          f"{len(bs)} puzzles, {dict(sorted(best_state.items()))}; without the largest: {sum(bs) - min(bs):+d}.\n")
        S["hindsight"] = {"mean_per_state": sum(per_state) / len(per_state), "states": len(per_state),
                          "best_fork_per_puzzle": best_state, "best_fork_sum": sum(bs),
                          "best_fork_sum_wo_largest": sum(bs) - min(bs)}
    armed = sum(r["actions"]["anchor"]["features"]["prefix_peak_after"] >= 44 for r in fk)
    P(f"PR armed (anchor prefix_peak_after >= 44) at {armed}/{len(fk)} states.")
    S["pr_armed"] = armed
    # features of PR
    pk = [r["actions"]["anchor"]["features"]["prefix_peak_after"] for r in fk]
    if pk:
        P(f"\nAnchor prefix peak after action at sampled states: min {min(pk)}, median {sorted(pk)[len(pk)//2]}, "
          f"max {max(pk)} (PR threshold 44).\n")
        S["prefix_peak_max"] = max(pk)

    # ---------------- stress
    if st:
        P("## Stress screen: stress-selected (train_pool)\n")
        P(f"Screened {len(st)} non-pilot train_pool puzzles (rule in pre-registration); non-exact: "
          f"{sum(not r['anchor128']['exact_fit'] for r in st)}; peak live max {max(r['anchor128']['peak_min'] for r in st)}; "
          f"screen CPU {sum(r['cpu_s'] for r in st):.1f} s\n")
        P("| puzzle | family | bits | closure | physical | exact | peak live |")
        P("|---|---|---|---|---|---|---|")
        for r in st:
            x = r["anchor128"]
            P(f"| {r['puzzle']} | {r['family']} | {r['bits']} | {x['closure']} | {x['physical']} | {x['exact_fit']} | {x['peak_min']} |")
        S["stress"] = {"n": len(st), "nonexact": sum(not r['anchor128']['exact_fit'] for r in st),
                       "peak_max": max(r['anchor128']['peak_min'] for r in st)}

    # ---------------- ledger
    by = {}
    for r in led:
        by[r["phase"]] = by.get(r["phase"], 0) + r["cpu_s"]
    P("\n## CPU ledger (bench lanes, process time)\n")
    P(" | ".join(f"{k}: {v:.1f} s" for k, v in by.items()) + f" | **total {sum(by.values()):.1f} s "
      f"({sum(by.values()) / 60:.1f} CPU-min)**")
    S["cpu"] = {k: round(v, 1) for k, v in by.items()}
    S["cpu_total"] = round(sum(by.values()), 1)

    if a.out_json:
        Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out_json).write_text(json.dumps(S, indent=1) + "\n")
    if a.publish:
        for src, dst in ((OUT / "rows.jsonl", "rank_physical_rows_v1.jsonl"),
                         (OUT / "rows_stress.jsonl", "rank_physical_stress_rows_v1.jsonl")):
            if not src.exists():
                continue
            tmp = EXCH / (dst + ".tmp")
            shutil.copyfile(src, tmp)
            os.replace(tmp, EXCH / dst)
            h = hashlib.sha256((EXCH / dst).read_bytes()).hexdigest()
            (EXCH / (dst + ".sha256")).write_text(f"{h}  {dst}\n")
            print(f"\npublished {EXCH / dst} sha256 {h}")



# ------------------------------------------------------------------------------------------------- smoke
def smoke(_):
    P = puzzles()
    p = next(x for x in P.values() if x.family == "tiny")
    pool, _, _ = rm.run_loop(p, K=128, nalt=1)
    rep = rp.squeeze_report(p, pool.defs, pool.pos)
    print(p.id, rep["closure"], rep["physical"], rep["exact_fit"], rep["peak_min"], rep["rebuilds"])


def pilot(args):
    """Manifest-driven pilot in the frozen spend order (resumable; each phase stops at its ledger cap)."""
    for f, cap in ((fixed, 1800), (stress, 1800), (forks, 1450), (u96, 1790)):
        args.cap = cap
        args.ids = ""
        f(args)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        return report_main(sys.argv[2:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, f in (("fixed", fixed), ("forks", forks), ("u96", u96), ("stress", stress), ("smoke", smoke), ("pilot", pilot)):
        s = sub.add_parser(name)
        s.add_argument("--ids", default="")
        s.add_argument("--cap", type=float, default=CAP_S)
        s.add_argument("--stress-cap", type=float, default=STRESS_CAP_S)
        s.add_argument("--stress", action="store_true", help="forks: write rows_stress.jsonl (stress-selected)")
        s.set_defaults(f=f)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
