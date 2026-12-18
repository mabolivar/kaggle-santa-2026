"""Wave 6 T2 report: decision tables from pairs.json + proof_rows + physical_rows + ledger (frozen rules).

Definitions (frozen with the manifest):
- Per pair and tier: certified outcome = separate(base, alt) on the charged costs; 'base'/'alt' = strict certified
  winner ("separated"); 'tie' = equal exact values (resolved, no winner); 'unresolved'; 'error' (job error, counts as
  unresolved); 'unsupported'/'excluded' (no query). Policy at a tier: the strict certified winner, else baseline.
- "Extra time" policy (gate): for each pair the strict winner from any tier above 2 s (all such tiers must agree;
  a conflict is a soundness error and the pair is treated as unresolved), else baseline.
- Newly separated: strictly separated by the extra-time policy and not strictly separated at 2 s.
- Physical delta d = L(base) - L(alt) (positive: the alternative is shorter). Physical winner: alt if d > 0, base if
  d < 0, tie if 0. Pre-LNS L = replayed length; post-LNS L = mean over seeds 0-2 of the LNS length.
  Strict agreement: physical winner == certified winner (a physical tie is non-agreement). Reversal: physical
  winner is the other action.
- Net replayed savings of a policy = sum over all pairs of L(base) - L(chosen) (unsupported/excluded/unresolved
  pairs contribute 0 and stay in the denominators).
- Gate (consider a larger proof-label study) iff all hold for the extra-time policy:
  (1) >= 4 newly separated pairs across >= 3 distinct parents;
  (2) >= 75% of the newly separated pairs agree strictly post-LNS;
  (3) post-LNS savings(extra) - savings(2 s) > 0 after removing the parent with the largest contribution to it.
  Otherwise: prioritise physical rollouts over more conditional certificates. If any planned job row is missing,
  or a separated pair lacks a physical row, the verdict is INCONCLUSIVE. Per-tier rows are reported as well.
Run: env PYTHONPATH=src python scripts/w6_t2_report.py  (writes docs/plans/w6_t2/summary.json, prints markdown)
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from santa import w6_t2 as T

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/plans/w6_t2"


def main():
    doc = json.loads((D / "pairs.json").read_text())
    pairs = doc["pairs"]
    proof = {r["job"]: r for r in T.jl_read(D / "proof_rows.jsonl")}
    phys = {r["job"]: r for r in T.jl_read(D / "physical_rows.jsonl")}
    ledger = T.jl_read(D / "ledger.jsonl")
    tiers = [f"{t:g}" for t in T.TIERS]
    missing, out_rows = [], []
    soundness = []
    for p in pairs:
        pid = p["pair_id"]
        row = {"pair_id": pid, "parent": p["parent"], "role": p["role"], "status": p["status"],
               "group_size": len(p.get("group", [])), "k_base": len(p.get("baseline", {}).get("writes", [])),
               "k_alt": len(p.get("alt", {}).get("writes", [])), "tiers": {}}
        for t in tiers:
            if p["status"] != "supported":
                row["tiers"][t] = {"outcome": p["status"]}
                continue
            rb, ra = proof.get(f"proof|{pid}|base|{t}"), proof.get(f"proof|{pid}|alt|{t}")
            if rb is None or ra is None:
                missing.append(f"proof {pid} {t}")
                row["tiers"][t] = {"outcome": "missing"}
                continue
            cpu = rb.get("process_cpu", 0) + ra.get("process_cpu", 0)
            if rb.get("error") or ra.get("error"):
                row["tiers"][t] = {"outcome": "error", "cpu": cpu, "error": rb.get("error") or ra.get("error")}
                continue
            s = T.separate(rb["cost_lo"], rb["cost_hi"], ra["cost_lo"], ra["cost_hi"])
            o = {"a": "base", "b": "alt"}.get(s["outcome"], s["outcome"])
            row["tiers"][t] = {"outcome": o, "margin_lo": s["margin_lo"], "cpu": cpu,
                               "base": [rb["cost_lo"], rb["cost_hi"]], "alt": [ra["cost_lo"], ra["cost_hi"]],
                               "q_status": [rb.get("q_status"), ra.get("q_status")],
                               "mismatch": any(abs(r.get("q_cpu", 0) - r.get("q_wall", 0)) >
                                               0.1 * max(r.get("q_wall", 0), 1e-9) for r in (rb, ra)
                                               if r.get("q_wall", 0) > 0.5),
                               "node_stop": any("nodes" in (r.get("q_reason") or "") for r in (rb, ra))}
        # cross-tier consistency (all intervals of one action must intersect; winners must not conflict)
        for a in ("base", "alt"):
            ivs = [row["tiers"][t][a] for t in tiers if a in row["tiers"][t]]
            if ivs:
                lo = max(x[0] for x in ivs)
                his = [x[1] for x in ivs if x[1] is not None]
                if his and lo > min(his):
                    soundness.append(f"{pid} {a}: tier intervals do not intersect {ivs}")
        wins = {row["tiers"][t]["outcome"] for t in tiers} & {"base", "alt"}
        if len(wins) > 1:
            soundness.append(f"{pid}: conflicting certified winners across tiers")
        extra = {row["tiers"][t]["outcome"] for t in tiers[1:]} & {"base", "alt"}
        row["extra"] = extra.pop() if len(extra) == 1 else ("conflict" if extra else "none")
        # physical
        if p["status"] in ("supported", "unsupported"):
            L = {}
            for a in ("base", "alt"):
                r = phys.get(f"physical|{pid}|{a}")
                if r is None:
                    missing.append(f"physical {pid} {a}")
                elif r.get("error"):
                    L[a] = {"error": r["error"]}
                else:
                    L[a] = {"pre": r["replayed_len"], "post": sum(x["len"] for x in r["lns"]) / len(r["lns"]),
                            "post_seeds": [x["len"] for x in r["lns"]], "dropped": r["dropped_writes"],
                            "dropped_plan": r["dropped_plan_writes"], "finish_cpu": r["finish_cpu"],
                            "lns_cpu": sum(x["cpu"] for x in r["lns"]), "sha": r["program_sha"],
                            "process_cpu": r.get("process_cpu"),
                            "lns_mismatch": any(x["cpu_wall_mismatch"] for x in r["lns"])}
            row["phys"] = L
            if all(a in L and "error" not in L[a] for a in ("base", "alt")):
                for ph in ("pre", "post"):
                    d = L["base"][ph] - L["alt"][ph]
                    row[f"d_{ph}"] = d
                    row[f"pw_{ph}"] = "alt" if d > 0 else ("base" if d < 0 else "tie")
        out_rows.append(row)

    def agree(row, w, ph):
        if w not in ("base", "alt") or f"pw_{ph}" not in row:
            return None
        pw = row[f"pw_{ph}"]
        return "agree" if pw == w else ("tie" if pw == "tie" else "reversal")

    def saving(row, w, ph):
        if w != "alt" or f"d_{ph}" not in row:
            return 0.0
        return float(row[f"d_{ph}"])

    def policy_table(get_w, label, cpu_tier=None):
        sep = [r for r in out_rows if get_w(r) in ("base", "alt")]
        res = {"policy": label, "separated": len(sep), "sep_parents": len({r["parent"] for r in sep}),
               "alt_winners": sum(1 for r in sep if get_w(r) == "alt"),
               "ties_certified": sum(1 for r in out_rows if get_w(r) == "tie")}
        for ph in ("pre", "post"):
            c = Counter(agree(r, get_w(r), ph) for r in sep)
            res[f"agree_{ph}"], res[f"tie_{ph}"], res[f"rev_{ph}"] = c["agree"], c["tie"], c["reversal"]
            res[f"nophys_{ph}"] = c[None]
            res[f"savings_{ph}"] = sum(saving(r, get_w(r), ph) for r in out_rows)
        if cpu_tier is not None:
            cpu = sum(r["tiers"][cpu_tier].get("cpu", 0) for r in out_rows)
            res["proof_cpu_s"] = round(cpu, 1)
            res["labels_per_cpu_h"] = round(len(sep) / (cpu / 3600), 2) if cpu > 0 else None
            res["agreeing_post_per_cpu_h"] = round(res["agree_post"] / (cpu / 3600), 2) if cpu > 0 else None
            res["proof_cpu_per_pair"] = round(cpu / max(1, sum(1 for r in out_rows if r["status"] == "supported")), 1)
        return res

    tables = [policy_table(lambda r, t=t: r["tiers"][t]["outcome"], f"{t} s", t) for t in tiers]
    tables.append(policy_table(lambda r: r["extra"], "extra (any tier > 2 s)"))
    t2 = tiers[0]

    def sep2(r):
        return r["tiers"][t2]["outcome"] in ("base", "alt")
    # incremental per tier vs 2 s, and the gate on the extra-time policy
    incr = {}
    for t in tiers[1:] + ["extra"]:
        get = (lambda r: r["extra"]) if t == "extra" else (lambda r, t=t: r["tiers"][t]["outcome"])
        new = [r for r in out_rows if get(r) in ("base", "alt") and not sep2(r)]
        ag = Counter(agree(r, get(r), "post") for r in new)
        diff = defaultdict(float)
        for r in out_rows:
            diff[r["parent"]] += saving(r, get(r), "post") - saving(r, r["tiers"][t2]["outcome"], "post")
        tot = sum(diff.values())
        best_parent = max(diff, key=lambda k: diff[k]) if diff else None
        wo_best = tot - (diff[best_parent] if best_parent else 0)
        pre_diff = sum(saving(r, get(r), "pre") - saving(r, r["tiers"][t2]["outcome"], "pre") for r in out_rows)
        incr[t] = {"new_separated": len(new), "new_parents": len({r["parent"] for r in new}),
                   "new_pairs": [r["pair_id"] for r in new], "new_agree_post": ag["agree"],
                   "new_tie_post": ag["tie"], "new_rev_post": ag["reversal"], "new_nophys": ag[None],
                   "savings_over_2s_pre": pre_diff, "savings_over_2s_post": tot, "best_parent": best_parent,
                   "savings_over_2s_post_wo_best": wo_best,
                   "c1": len(new) >= 4 and len({r["parent"] for r in new}) >= 3,
                   "c2": bool(new) and ag["agree"] >= 0.75 * len(new),
                   "c3": wo_best > 0}
        incr[t]["all"] = incr[t]["c1"] and incr[t]["c2"] and incr[t]["c3"]
    sep_any = [r for r in out_rows if any(r["tiers"][t]["outcome"] in ("base", "alt") for t in tiers)]
    nophys_sep = [r["pair_id"] for r in sep_any if "d_post" not in r]
    if missing or nophys_sep:
        verdict = "INCONCLUSIVE (incomplete coverage)"
    elif incr["extra"]["all"]:
        verdict = "CONSIDER a larger proof-label study (all three conditions hold)"
    else:
        verdict = "PRIORITISE PHYSICAL ROLLOUTS over more conditional certificates (rule fails)"
    # physical / rollout cost reference
    ph_rows = [r for r in out_rows if r.get("phys")]
    fin = [x["finish_cpu"] for r in ph_rows for x in r["phys"].values() if "finish_cpu" in x]
    pcpu = [x["process_cpu"] for r in ph_rows for x in r["phys"].values() if x.get("process_cpu")]
    shas = Counter(x["sha"] for r in ph_rows for x in r["phys"].values() if "sha" in x)
    led_total = sum(float(r.get("cpu_s", 0)) for r in ledger)
    summ = {"verdict": verdict, "missing": missing, "soundness": soundness, "nophys_separated": nophys_sep,
            "tables": tables, "incremental": incr,
            "status_counts": Counter(p["status"] for p in pairs),
            "parents_supported": len({p["parent"] for p in pairs if p["status"] == "supported"}),
            "errors": {"proof": sum(1 for r in proof.values() if r.get("error")),
                       "physical": sum(1 for r in phys.values() if r.get("error"))},
            "proof_rows": len(proof), "physical_rows": len(phys),
            "rollout_cost": {"finish_cpu_per_branch_mean": round(sum(fin) / len(fin), 2) if fin else None,
                             "finish_cpu_per_pair_mean": round(2 * sum(fin) / len(fin), 2) if fin else None,
                             "physical_job_cpu_per_branch_mean": round(sum(pcpu) / len(pcpu), 2) if pcpu else None,
                             "pairs_with_physical_label": sum(1 for r in ph_rows if "d_pre" in r)},
            "repeated_programs": {k: v for k, v in shas.items() if v > 1},
            "ledger_total_cpu_s": round(led_total, 1), "rows": out_rows}
    (D / "summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True, default=list) + "\n")
    print(json.dumps({k: v for k, v in summ.items() if k != "rows"}, indent=1, default=list))


if __name__ == "__main__":
    main()
