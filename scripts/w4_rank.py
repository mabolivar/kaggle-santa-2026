#!/usr/bin/env python3
"""w4_rank CLI.  PYTHONPATH=src python scripts/w4_rank.py <mode>

Phase 1 (this commit): `smoke` (end-to-end S/D/R + H on SYNTHETIC labels, fixture diagnostic only) and `evaluate`.
`collect` and `fit` as stand-alone modes on practice data are GATED (Wave 4 L release gate) and refuse to run; the same
loops are exercised by `smoke` through santa.w4_rank.run_arm. No practice, scored or v19b data is read here.
Timed runs: flock -n /home/user/wt3/bench2.lock taskset -c 2 ...   (development: taskset -c 0-1)
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import w4_contract as C  # noqa: E402
from santa import w4_rank as R  # noqa: E402

OUT = ROOT / "docs/plans/w4_rank-data"


def summarize_eval(rows):
    n = len(rows)
    solved = [r for r in rows if r["status"] == "solved"]
    return {"n": n, "solved": len(solved), "step_cap_or_empty": n - len(solved),
            "mean_len_solved": float(np.mean([r["len"] for r in solved])) if solved else None,
            "mean_excess_over_opt": float(np.mean([r["len"] - r["opt"] for r in solved])) if solved else None,
            "opt_hits": sum(1 for r in solved if r["len"] == r["opt"])}


def smoke(a):
    t0 = time.process_time()
    OUT.mkdir(parents=True, exist_ok=True)
    env = R.ArithEnv(registers=6)
    allp = R.synthetic_parents(60, 1)
    train = [(p, s) for p, s in allp if s == "train"]
    held = [(p, s) for p, s in allp if s == "heldout"]
    nd, nr = a.demo, a.per_round
    demo, r1, r2 = train[:nd], train[nd:nd + nr], train[nd + nr:nd + 2 * nr]
    assert len(r2) == nr, "not enough train parents"
    res = {"manifest": "w4_manifest a15d13346d09a76e", "schema_hash": R.SCHEMA_HASH, "features": list(R.FEATURES), "steps": a.steps,
           "betas": [0.5, 0.0], "parents": {"train_total": len(train), "heldout_total": len(held), "demo": nd, "per_round": nr},
           "arms": {}, "checkpoints": {}}
    H = R.HeuristicPolicy(env)
    evH = R.evaluate(env, held, H, True)
    res["H_heldout"] = summarize_eval(evH)
    traj = None
    for seed in a.seeds:
        lab = R.SyntheticRelaxedLabels()
        m0, ds0, info = R.make_common(seed, env, lab, demo, a.steps)
        h0 = m0.save(OUT / f"seed{seed}_common.json")
        res["checkpoints"][f"seed{seed}/common"] = h0
        res[f"seed{seed}_common"] = {**info, "states": len(ds0.samples), "label_stats": R.stats_fraction(ds0),
                                     "heldout": summarize_eval(R.evaluate(env, held, R.LearnedPolicy(m0, env), True))}
        for arm in ("S", "D", "R"):
            labs = R.SyntheticRelaxedLabels()
            out = R.run_arm(arm, seed, env, labs, demo, [r1, r2], a.steps, common=(m0, ds0))
            h = out["model"].save(OUT / f"seed{seed}_{arm}_final.json")
            res["checkpoints"][f"seed{seed}/{arm}"] = h
            res["arms"][f"seed{seed}/{arm}"] = {"log": out["log"], "label_stats": R.stats_fraction(out["ds"]), "teacher_calls": labs.calls,
                                                "teacher_cpu": round(labs.cpu, 3),
                                                "heldout": summarize_eval(R.evaluate(env, held, R.LearnedPolicy(out["model"], env), True)),
                                                "episodes": [{"round": i + 1, "outcomes": [e["outcome"] for e in eps], "mistakes": [len(e["mistakes"]) for e in eps],
                                                              "lengths": [e["length"] for e in eps]} for i, eps in enumerate(out["episodes"])]}
            if traj is None and arm == "D":     # one complete corrected trace: first round-1 episode that has a student mistake
                for e in out["episodes"][0]:
                    if e["mistakes"]:
                        traj = [{"step": r["step"], "proposed": r["proposed_action"], "executed": r["executed_action"],
                                 "intervention": r["intervention"], "state_key": r["state_key"][:12]} for r in e["rows"]]
                        traj = {"seed": seed, "episode_outcome": e["outcome"], "rows": traj}
                        break
    res["corrected_trajectory"] = traj
    res["cpu_total"] = round(time.process_time() - t0, 2)
    json.dump(res, open(OUT / "smoke_results.json", "w"), indent=1, default=str)
    cs = {"H": res["H_heldout"]}
    for k, v in res["arms"].items():
        cs[k] = v["heldout"]
    print(json.dumps(cs, indent=1))
    print("cpu", res["cpu_total"])


def teacher_fixture(a):
    """S/D/R on T's exact tiny relaxed labels (w4_teacher exchange v1). Fixture diagnostic: relaxed scope, tiny domain."""
    t0 = time.process_time()
    OUT.mkdir(parents=True, exist_ok=True)
    env = R.ArithEnv(registers=6)
    T = R.TeacherReleaseLabels(ROOT / "docs/plans/w4_exchange/w4_teacher")
    allp = T.parents()
    train = [(p, s) for p, s in allp if s == "train"]
    held = [(p, s) for p, s in allp if s == "heldout"]
    for p, s in allp:
        assert s == C.synthetic_split(p["starts"], p["goals"], p["limit"]), "T split != contract split"
    nd, nr = a.demo, a.per_round
    demo, r1, r2 = train[:nd], train[nd:nd + nr], train[nd + nr:nd + 2 * nr]
    assert len(r2) == nr
    res = {"labels": "w4_teacher tiny v1 relaxed_full, SHA256SUMS sha 2be2b0e9...", "scope": "relaxed_full", "proof_status": "EXACT only",
           "parents": {"total": len(allp), "train": len(train), "heldout": len(held), "demo": nd, "per_round": nr},
           "steps": a.steps, "arms": {}, "checkpoints": {}}
    H = R.HeuristicPolicy(env)
    evH = R.evaluate(env, held, H, True)
    res["H_heldout"] = summarize_eval(evH)
    for seed in a.seeds:
        m0, ds0, info = R.make_common(seed, env, T, demo, a.steps)
        res["checkpoints"][f"seed{seed}/common"] = m0.save(OUT / f"tfix_seed{seed}_common.json")
        res["arms"][f"seed{seed}/common"] = {"heldout": summarize_eval(R.evaluate(env, held, R.LearnedPolicy(m0, env), True)),
                                             "label_stats": R.stats_fraction(ds0)}
        for arm, w in (("S", "regret"), ("D", "regret"), ("R", "regret"), ("R", "unweighted")):
            name = arm if w == "regret" else "Runw"
            out = R.run_arm(arm, seed, env, T, demo, [r1, r2], a.steps, common=(m0, ds0), weight=w)
            res["checkpoints"][f"seed{seed}/{name}"] = out["model"].save(OUT / f"tfix_seed{seed}_{name}_final.json")
            res["arms"][f"seed{seed}/{name}"] = {"log": out["log"], "label_stats": R.stats_fraction(out["ds"]),
                                                 "heldout": summarize_eval(R.evaluate(env, held, R.LearnedPolicy(out["model"], env), True)),
                                                 "episodes": [{"outcomes": [e["outcome"] for e in eps], "mistakes": [len(e["mistakes"]) for e in eps]} for eps in out["episodes"]]}
    T.assert_joined()
    res["join"] = {"queries": T.calls, "joined": T.joined, "missed": T.missed}
    res["cpu_total"] = round(time.process_time() - t0, 2)
    json.dump(res, open(OUT / "teacher_fixture_results.json", "w"), indent=1)
    print(json.dumps({k: (v["heldout"]) for k, v in res["arms"].items()}, indent=0)[:3000])
    print("H", res["H_heldout"], "join", res["join"], "cpu", res["cpu_total"])


def evaluate_cmd(a):
    env = R.ArithEnv(registers=6)
    m = R.Scorer.load(a.checkpoint)
    held = [(p, s) for p, s in R.synthetic_parents(60, 1) if s == "heldout"]
    print(json.dumps(summarize_eval(R.evaluate(env, held, R.LearnedPolicy(m, env), True))))


def gated(a):
    sys.exit("GATED: stand-alone collect/fit on practice data waits for the coordinator's L release gate (Phase 2).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="mode", required=True)
    s = sp.add_parser("smoke")
    s.add_argument("--steps", type=int, default=300)
    s.add_argument("--demo", type=int, default=6)
    s.add_argument("--per-round", type=int, default=6)
    s.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    s.set_defaults(f=smoke)
    t = sp.add_parser("teacher-fixture")
    t.add_argument("--steps", type=int, default=300)
    t.add_argument("--demo", type=int, default=8)
    t.add_argument("--per-round", type=int, default=12)
    t.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    t.set_defaults(f=teacher_fixture)
    e = sp.add_parser("evaluate")
    e.add_argument("--checkpoint", required=True)
    e.set_defaults(f=evaluate_cmd)
    for n in ("collect", "fit"):
        sp.add_parser(n).set_defaults(f=gated)
    a = ap.parse_args()
    a.f(a)
