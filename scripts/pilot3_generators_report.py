#!/usr/bin/env python3
"""Summaries for pilot3 G2: `gate` (train novelty counts) and `paired` (tails, R8 lengths)."""
from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter

ROOT = os.path.join(os.path.dirname(__file__), "..")
D = os.path.join(ROOT, "docs/plans/pilot3_generators-data")


def rows(split, tag=""):
    return [json.loads(ln) for ln in open(os.path.join(D, f"rows_{split}{tag}.jsonl"))]


def gate(split="train", tag=""):
    R = rows(split, tag)
    S = [(r["puzzle"], s) for r in R for s in r["states"]]
    out = {"n_puzzles": len(R), "n_states": len(S), "arms": {}}
    present = [a for a in ("A", "S", "P") if a in S[0][1]["changed"]]
    for a in present:
        ch = sorted({p for p, s in S if s["changed"][a]})
        out["arms"][a] = {"puzzles_changed": len(ch), "puzzles": ch, "changed_states": sum(s["changed"][a] for _, s in S),
                          "gate_ge5": len(ch) >= 5}
    A = [s["meta"]["A"] for _, s in S if "A" in s["meta"]]
    if A:
      out["A"] = {"eligible_states": sum(m["eligible"] for m in A), "window_changed": sum(m["window_changed"] for m in A),
                "eligible_puzzles": len({p for p, s in S if s["meta"]["A"]["eligible"]})}
    P = [s["meta"]["P"] for _, s in S]
    out["P"] = {"states_extras_t": sum(m["extras_t"] > 0 for m in P), "states_extras_window": sum(m["extras_window"] > 0 for m in P),
                "chain_extras_in_t_list_total": sum(m["extras_t"] for m in P)}
    Sm = [s["meta"]["S"] for _, s in S]
    out["S"] = {"states_with_more_than_1_candidate": sum(m["n_cands"] > 1 for m in Sm),
                "chosen": dict(Counter(m.get("chosen") for m in Sm if m["n_cands"] > 1)),
                "strict_better_price_than_C": sum(1 for m in Sm if m["n_cands"] > 1 and min(m["scores"].values()) < m["scores"]["C"]),
                "lookahead_calls": sum(r["stats"]["lookahead_calls"] for r in R)}
    out["distinct_first_actions_per_state"] = dict(sorted(Counter(s["distinct_first_actions"] for _, s in S).items()))
    out["legal_witness"] = {"checked": sum(r["stats"]["legal_checked"] for r in R), "violations": sum(r["stats"]["legal_violations"] for r in R)}
    out["cpu"] = {"total": round(sum(r["cpu_total"] for r in R), 1),
                  "construct": round(sum(r["control"]["cpu_construct"] for r in R), 1),
                  **{f"hook_{k}": round(sum(r["control"]["hook_cpu"].get(k, 0) for r in R), 1) for k in "CPAS"},
                  "generation": round(sum(r["stats"]["cpu_gen"] for r in R), 1),
                  "lookahead": round(sum(r["stats"]["cpu_lookahead"] for r in R), 1)}
    return out


def paired(split="val", tag="", arms=("A", "S", "P")):
    R = rows(split, tag)
    out = {"split": split, "n": len(R), "arms": {}}
    for a in arms:
        per = {}
        for r in R:
            x = r["arms"].get(a)
            c = r["control"]
            if x is None or "r8_mean" not in x:
                continue
            per[r["puzzle"]] = {"changed": x["changed"], "ctl_r8": c["r8_mean"], "arm_r8": x["r8_mean"], "d_r8": x["r8_mean"] - c["r8_mean"],
                                "d_virtual": x["virtual"] - c["virtual"], "imm": x.get("imm_len_delta", 0), "seq": x.get("seq_delta"),
                                "verified": x.get("verified", c["verified"]),
                                "failed_r8": [v["failed"] for v in x.get("r8", {}).values()],
                                "cpu_arm": x.get("cpu", r["control"]["cpu_construct"]), "cpu_ctl": c["cpu_construct"]}
        d = [v["d_r8"] for v in per.values()]
        w, t, l = sum(x < 0 for x in d), sum(x == 0 for x in d), sum(x > 0 for x in d)
        big = min(d) if d else 0
        rng = random.Random(0)
        bs = sorted(sum(rng.choice(d) for _ in d) for _ in range(2000)) if d else [0, 0]
        ps = list(per.items())
        out["arms"][a] = {"n": len(d), "sum_r8": sum(d), "sum_virtual": sum(v["d_virtual"] for v in per.values()),
                          "WTL": [w, t, l], "sum_without_largest_win": sum(d) - big if big < 0 else sum(d),
                          "largest_win": min(ps, key=lambda kv: kv[1]["d_r8"])[0:2] if ps else None,
                          "largest_loss": max(ps, key=lambda kv: kv[1]["d_r8"])[0:2] if ps else None,
                          "boot95_sum": [bs[50], bs[-51]], "changed_puzzles": sum(v["changed"] for v in per.values()),
                          "per_puzzle": per}
    ctl = {r["puzzle"]: r["control"]["r8_mean"] for r in R}
    best = {p: min([ctl[p]] + [out["arms"][a]["per_puzzle"][p]["arm_r8"] for a in out["arms"] if p in out["arms"][a]["per_puzzle"]]) for p in ctl}
    out["hindsight_min_sum_vs_control_diagnostic_only"] = sum(best[p] - ctl[p] for p in ctl)
    return out


if __name__ == "__main__":
    which, split = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "train")
    tag = sys.argv[3] if len(sys.argv) > 3 else ""
    res = gate(split, tag) if which == "gate" else paired(split, tag, tuple(sys.argv[4].split(",")) if len(sys.argv) > 4 else ("S", "P"))
    json.dump(res, open(os.path.join(D, f"summary_{which}_{split}{tag}.json"), "w"), indent=1)
    if which == "gate":
        print(json.dumps(res, indent=1))
    else:
        print(res["n"], res["hindsight_min_sum_vs_control_diagnostic_only"])
        for a, v in res["arms"].items():
            print(a, {k: v[k] for k in v if k != "per_puzzle"})
