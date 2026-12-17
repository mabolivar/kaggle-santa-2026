#!/usr/bin/env python3
"""D3 report: tables from rows_*.jsonl / cases_*.jsonl (no model fitting).  Writes docs/plans/pilot3_labels-data/report.json."""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pilot3_labels as drv  # noqa: E402

OUT = drv.OUT


def load_states():
    S = []
    for f in sorted(glob.glob(str(OUT / "rows_*.jsonl"))):
        for l in open(f):
            S += json.loads(l)["states"]
    return S


def stats(S, U):
    rows = []
    for s in S:
        if s["status"] != "ok":
            rows.append({"puzzle": s["puzzle"], "key": s["key"], "status": s["status"], "reason": s.get("reason")})
            continue
        rec = s["recorded"]
        o, n = s["squeeze"], s["r8"]
        vo, vn = o["v"], n["v"]
        ao, an = o["a"], n["a"]
        n_rows = len(s["sources"])
        rows.append({
            "puzzle": s["puzzle"], "key": s["key"], "di": s["di"], "status": "ok", "n_label_rows": n_rows,
            "sources": s["sources"], "virtual": s["virtual"],
            "recorded_v": rec["v"], "recorded_a": rec["a"], "old_v": vo, "old_a": ao, "r8_v": vn, "r8_a": an,
            "replay_matches_recorded": (vo == rec["v"] and ao == rec["a"]),
            "reversed": ao != an, "dir": f"{ao}->{an}" if ao != an else None,
            "tie_old": vo[0] == vo[1], "tie_new": vn[0] == vn[1],
            "margin_old": vo[0] - vo[1], "margin_new": vn[0] - vn[1],
            "regret_old_label_under_r8": vn[ao] - min(vn), "regret_new_label_under_old": vo[an] - min(vo),
            "cost_change": [vn[0] - vo[0], vn[1] - vo[1]],
            "r8_used": [d.get("used") for d in n["detail"]],
            "obs": U[(s["puzzle"], tuple(s["key"]))]["rec"]["obs"], "build_cpu": s.get("build_cpu"),
        })
    return rows


def summarize(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    def agg(sub, weight=False):
        w = (lambda r: r["n_label_rows"]) if weight else (lambda r: 1)
        return {
            "n": sum(w(r) for r in sub),
            "nonanchor_old": sum(w(r) for r in sub if r["old_a"] == 1), "nonanchor_new": sum(w(r) for r in sub if r["r8_a"] == 1),
            "reversals": sum(w(r) for r in sub if r["reversed"]),
            "rev_0to1": sum(w(r) for r in sub if r["dir"] == "0->1"), "rev_1to0": sum(w(r) for r in sub if r["dir"] == "1->0"),
            "ties_old": sum(w(r) for r in sub if r["tie_old"]), "ties_new": sum(w(r) for r in sub if r["tie_new"]),
            "states_with_cost_change": sum(w(r) for r in sub if any(r["cost_change"])),
            "puzzles_reversed": len({r["puzzle"] for r in sub if r["reversed"]}),
            "puzzles": len({r["puzzle"] for r in sub}),
            "mean_abs_margin_old": float(np.mean([abs(r["margin_old"]) for r in sub])) if sub else None,
            "mean_abs_margin_new": float(np.mean([abs(r["margin_new"]) for r in sub])) if sub else None,
            "sum_regret_old_label_under_r8": sum(w(r) * r["regret_old_label_under_r8"] for r in sub),
        }
    out = {"unique_all": agg(ok), "labels_all": agg(ok, True),
           "unreconstructible": [r for r in rows if r["status"] != "ok"],
           "replay_mismatch": [(r["puzzle"], r["key"], r["recorded_v"], r["old_v"]) for r in ok if not r["replay_matches_recorded"]]}
    for name, sel in (("r6_12", lambda r: r["di"] in (6, 12)), ("r18_24", lambda r: r["di"] in (18, 24))):
        out["unique_" + name] = agg([r for r in ok if sel(r)])
        out["labels_" + name] = agg([r for r in ok if sel(r)], True)
    for d in (6, 12, 18, 24):
        out[f"unique_di{d}"] = agg([r for r in ok if r["di"] == d])
    # observability: reversed states vs states sharing a near-identical observation (L-inf <= 0.05) with different new label
    O = np.array([r["obs"] for r in ok])
    near = []
    for i, r in enumerate(ok):
        if not r["reversed"]:
            continue
        d = np.abs(O - O[i]).max(1)
        d[i] = 9
        j = [k for k in np.argsort(d)[:3] if d[k] <= 0.05]
        near.append({"puzzle": r["puzzle"], "key": r["key"], "di": r["di"], "dir": r["dir"], "nn_linf": float(np.sort(d)[0]),
                     "near_neighbours": [{"puzzle": ok[k]["puzzle"], "key": ok[k]["key"], "old_a": ok[k]["old_a"], "new_a": ok[k]["r8_a"],
                                           "linf": float(d[k])} for k in j]})
    out["reversed_states_obs_neighbours"] = near
    out["per_state"] = [{k: v for k, v in r.items() if k != "obs"} for r in rows]
    return out


def main():
    U = drv.unique_states()
    rows = stats(load_states(), U)
    rep = summarize(rows)
    cases = []
    for f in sorted(glob.glob(str(OUT / "cases_*.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            if r["status"] != "ok":
                cases.append(r)
                continue
            cases.append({"puzzle": r["puzzle"], "key": r["key"], "di": r["di"], "virtual": r["virtual"], "old_v": r["squeeze"]["v"],
                          "old_a": r["squeeze"]["a"], "r8_v": r["r8"]["v"], "r8_a": r["r8"]["a"], "r8_used": [d.get("used") for d in r["r8"]["detail"]],
                          "reversed": r["squeeze"]["a"] != r["r8"]["a"], "cpu": r["cpu_state"]})
    rep["case_studies"] = cases
    led = [json.loads(l) for l in open(OUT / "cpu_ledger.jsonl")]
    rep["cpu_total"] = round(sum(x["cpu"] for x in led), 1)
    rep["manifest_hash"] = drv.MANIFEST_HASH
    json.dump(rep, open(OUT / "report.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("per_state", "reversed_states_obs_neighbours")}, indent=1, default=str))
    for r in rep["per_state"]:
        if r["status"] == "ok" and (r["reversed"] or r["cost_change"] != [0, 0] or not r["replay_matches_recorded"]):
            print(r["puzzle"], r["key"], r["di"], "old", r["old_v"], r["old_a"], "r8", r["r8_v"], r["r8_a"], "virt", r["virtual"], r["r8_used"], "rows", r["n_label_rows"])


if __name__ == "__main__":
    main()
