"""R5 report: aggregate submissions/rank_physical/*.jsonl into markdown tables (stdout) and summary JSON.

  python3 scripts/rank_physical_report.py [--out-json docs/plans/rank_physical-data/summary.json]
  python3 scripts/rank_physical_report.py --publish    # also copy rows to /home/user/wt2/exchange (+ .sha256)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("RP_OUT", ROOT / "submissions" / "rank_physical"))
EXCH = Path("/home/user/wt2/exchange")


def jl(p):
    return [json.loads(l) for l in open(p) if l.strip()] if p.exists() else []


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-json", default="")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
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
    for rule in ("K128", "cond96", "P46", "both"):
        dl, sa, su, ca, cu, n96a, n96u, miss = [], 0, 0, 0.0, 0.0, 0, 0, 0
        for r in fx:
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
        P(f"| {rule} | {len(dl)} (missing {miss}) | {sa} | {su} | {su - sa:+d} | {w}/{t}/{l} | [{lo}, {hi}] | "
          f"{ca:.1f} | {cu:.1f} | {n96a}/{n96u} |")
        S["retry"][rule] = {"n": len(dl), "missing": miss, "anchor": sa, "u7": su, "delta": su - sa,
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


if __name__ == "__main__":
    main()
