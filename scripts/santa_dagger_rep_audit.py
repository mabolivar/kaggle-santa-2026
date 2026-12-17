#!/usr/bin/env python3
"""D2 step 4 audit (offline, no simulator CPU): reads per-seed pilot data + rescore rows.

  python scripts/santa_dagger_rep_audit.py --seed seed0=DIR0 seed1=DIR1 --rescore seed0+1=DIR --out audit.json
Uses the isolated venv (torch needed for student probabilities).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import santa_dagger_pilot as sd  # noqa: E402

LATE = (18, 24)


def jl(p):
    p = Path(p)
    return [json.loads(l) for l in open(p)] if p.exists() else []


def policy(path):
    env = sd.make_env_class()(sd.Sim(), [])
    bc = sd.make_bc(env.observation_space, env.action_space, 0, batch_size=8)
    ck = torch.load(path)
    bc.policy.load_state_dict(ck["policy"] if "policy" in ck else ck)
    return bc.policy


def probs(pol, obs):
    with torch.no_grad():
        o = torch.as_tensor(np.asarray(obs, np.float32))
        return torch.softmax(pol.get_distribution(o).distribution.logits, -1).numpy()


def labelled(seed_dir):
    """All labelled steps of one seed: (round, arm, step)."""
    d = Path(seed_dir)
    out = [(0, "expert", s) for s in json.load(open(d / "round0_demo.json"))["steps"]]
    for rnd in (1, 2):
        for pr in jl(d / f"round{rnd}_pairs.jsonl"):
            for arm in ("static", "dagger"):
                if arm in pr:
                    out += [(rnd, arm, s) for s in pr[arm]["steps"]]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", nargs="+", required=True)
    ap.add_argument("--rescore", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    dirs = dict(x.split("=", 1) for x in a.seed)
    res = {"late_deviation": {}, "collection_probs": {}, "val_probs": {}, "collisions": {}, "overlap": {}}
    allsteps = {}
    for sd_, d in dirs.items():
        L = labelled(d)
        allsteps[sd_] = L
        # --- A. expert deviations by decision round (di), size = anchor length minus chosen length
        dev = defaultdict(lambda: {"labels": 0, "expert_not_anchor": 0, "sizes": []})
        for rnd, arm, s in L:
            k = f"di{s['di']}"
            dev[k]["labels"] += 1
            if s["expert"] != 0:
                dev[k]["expert_not_anchor"] += 1
                dev[k]["sizes"].append(s["values"][0] - s["values"][1])
        res["late_deviation"][sd_] = {k: dict(v) for k, v in sorted(dev.items(), key=lambda kv: int(kv[0][2:]))}
        # unique-state version for late rounds (each state once)
        seen, late = set(), {"labels_unique_states": 0, "expert_not_anchor": 0, "sizes": []}
        for rnd, arm, s in L:
            if s["di"] in LATE and s["state"] not in seen:
                seen.add(s["state"])
                late["labels_unique_states"] += 1
                if s["expert"] != 0:
                    late["expert_not_anchor"] += 1
                    late["sizes"].append(s["values"][0] - s["values"][1])
        res["late_deviation"][sd_]["late_rounds_18_24_unique_states"] = late
        # --- B. student probabilities at collection decisions (collecting policy)
        d = Path(d)
        pols = {(1, "static"): policy(d / "common_bc.pt"), (1, "dagger"): policy(d / "common_bc.pt"),
                (2, "static"): policy(d / "common_bc.pt"), (2, "dagger"): policy(d / "dagger_after_r1.pt")}
        cp = {}
        for (rnd, arm), pol in pols.items():
            st = [s for r, ar, s in L if r == rnd and ar == arm]
            if not st:
                continue
            p = probs(pol, [s["obs"] for s in st])
            lab = np.array([s["expert"] for s in st])
            cp[f"r{rnd}_{arm}"] = {"n": len(st), "p_B_mean": float(p[:, 1].mean()), "p_B_max": float(p[:, 1].max()),
                                   "p_expert_label_mean": float(p[np.arange(len(st)), lab].mean()),
                                   "argmax_disagree": int((p.argmax(1) != lab).sum()),
                                   "n_uncertain_0.1_0.9": int(((p[:, 1] > 0.1) & (p[:, 1] < 0.9)).sum()),
                                   "by_di": {str(di): [round(float(x), 4) for x in p[[i for i, s in enumerate(st) if s["di"] == di], 1]]
                                             for di in sorted({s["di"] for s in st})}}
        res["collection_probs"][sd_] = cp
        # round-2 overlap Static vs DAgger (collected states)
        s2 = {arm: {s["state"] for r, ar, s in L if r == 2 and ar == arm} for arm in ("static", "dagger")}
        anch = {arm: sum(1 for r, ar, s in L if r == 2 and ar == arm and not s["off_anchor"]) for arm in ("static", "dagger")}
        n2 = {arm: sum(1 for r, ar, s in L if r == 2 and ar == arm) for arm in ("static", "dagger")}
        res["overlap"][sd_] = {"round2_states": {k: len(v) for k, v in s2.items()}, "round2_shared": len(s2["static"] & s2["dagger"]),
                               "round2_labels": n2, "round2_labels_on_anchor_path": anch,
                               "round2_expert_not_anchor": {arm: sum(1 for r, ar, s in L if r == 2 and ar == arm and s["expert"] != 0) for arm in ("static", "dagger")}}
    # --- C. observation collisions, over every labelled state of every seed (dedupe by state hash)
    uniq = {}
    for sd_, L in allsteps.items():
        for rnd, arm, s in L:
            e = uniq.setdefault(s["state"], {"obs": s["obs"], "labels": set(), "di": s["di"], "puzzle": s["puzzle"]})
            e["labels"].add(s["expert"])
    keys = list(uniq)
    O = np.array([uniq[k]["obs"] for k in keys], np.float64)
    lab_consistent = all(len(v["labels"]) == 1 for v in uniq.values())
    exact = defaultdict(list)
    for i, k in enumerate(keys):
        exact[tuple(np.round(O[i], 6))].append(i)
    coll_exact = [g for g in exact.values() if len(g) > 1]
    lab = np.array([min(uniq[k]["labels"]) for k in keys])
    near = []
    for tol in (1e-3, 1e-2, 5e-2):
        D = np.abs(O[:, None, :] - O[None, :, :]).max(-1)
        iu = np.triu_indices(len(keys), 1)
        m = D[iu] < tol
        diff = m & (lab[iu[0]] != lab[iu[1]])
        near.append({"tol_linf": tol, "pairs_within_tol": int(m.sum()), "pairs_with_different_expert_label": int(diff.sum())})
    res["collisions"] = {"unique_labelled_states": len(keys), "state_label_consistent_across_seeds_arms": lab_consistent,
                         "exact_obs_groups_gt1": len(coll_exact),
                         "exact_obs_groups_with_different_labels": sum(1 for g in coll_exact if len({int(lab[i]) for i in g}) > 1),
                         "near": near, "labelled_not_anchor": int((lab != 0).sum()),
                         "note": "states = distinct simulator states (shash); obs rounded to 6 dp"}
    # --- val: probabilities of final policies on val trajectories, and visited-state overlap
    resc = jl(Path(a.rescore) / "rescore_rows.jsonl")
    fin = {}
    for sd_, d in dirs.items():
        d = Path(d)
        fin[sd_] = {"bc": policy(d / "common_bc.pt"), "static": policy(d / "static_final.pt"), "dagger": policy(d / "dagger_final.pt")}
    val = {}
    for sd_ in dirs:
        for arm in ("bc", "static", "dagger"):
            ps, own_path_off = [], 0
            n_dec = n_off = 0
            for r in resc:
                for v in r["vectors"]:
                    if [sd_, arm] not in [w[:2] for w in v["who"]]:
                        continue
                    p = probs(fin[sd_][arm], v["obs_path"])
                    ps.append(p)
                    acts = v["actions"]
                    for j, x in enumerate(acts):
                        n_dec += 1
                        if any(acts[:j]):
                            n_off += 1
            P = np.concatenate(ps) if ps else np.zeros((0, 2))
            val[f"{sd_}_{arm}"] = {"decisions": int(len(P)), "p_B_mean": float(P[:, 1].mean()), "n_p_B_in_0.1_0.9": int(((P[:, 1] > 0.1) & (P[:, 1] < 0.9)).sum()),
                                   "n_p_B_in_0.4_0.6": int(((P[:, 1] > 0.4) & (P[:, 1] < 0.6)).sum()),
                                   "argmax_B": int((P[:, 1] > 0.5).sum()), "decisions_after_a_deviation": n_off}
    res["val_probs"] = val
    # val visited-state overlap
    vis = defaultdict(set)
    for r in resc:
        for v in r["vectors"]:
            for sd_, arm, _ in v["who"]:
                vis[(sd_, arm)].update(v["state_path"])
    ov = {}
    for sd_ in dirs:
        s, dg = vis[(sd_, "static")], vis[(sd_, "dagger")]
        ov[sd_] = {"static_states": len(s), "dagger_states": len(dg), "shared": len(s & dg), "anchor_states": len(vis[(sd_, "anchor")]),
                   "dagger_not_in_anchor": len(dg - vis[(sd_, "anchor")]), "static_not_in_anchor": len(s - vis[(sd_, "anchor")])}
    res["overlap"]["val_visited"] = ov
    # nearest-train-obs distance for val decision observations (does the student see unfamiliar states?)
    trainO = O
    dists = []
    for r in resc:
        for v in r["vectors"]:
            for o in v["obs_path"]:
                dists.append(float(np.abs(trainO - np.asarray(o)).max(1).min()))
    res["val_probs"]["nearest_train_obs_linf"] = {"n": len(dists), "median": float(np.median(dists)), "p90": float(np.percentile(dists, 90)), "max": float(max(dists))}
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1)[:6000])


if __name__ == "__main__":
    main()
