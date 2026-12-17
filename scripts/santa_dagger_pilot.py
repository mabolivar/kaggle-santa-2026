#!/usr/bin/env python3
"""Pilot D driver.  Use the isolated venv:  /home/user/wt3/venv-santa_dagger_pilot/bin/python scripts/santa_dagger_pilot.py <stage>

  demo      round 0 (beta=1) on the demo puzzles + common BC checkpoint
  rounds    clone checkpoint into Static / DAgger; rounds with beta 0.5 then 0.0; fits after each
  eval      whole-trajectory evaluation (no expert) of anchor / BC / Static / DAgger on the validation puzzles
            (+ optional direct-expert subset), resumable per puzzle
  analyze   paired statistics and decision table

Timed runs: flock -n /home/user/wt3/bench2.lock taskset -c 2 <cmd>  (else bench3.lock / core 3).
Env: OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import torch  # noqa: E402
from stable_baselines3.common.vec_env import DummyVecEnv  # noqa: E402

from santa import santa_dagger_pilot as sd  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

torch.set_num_threads(1)
MAN = ROOT / "docs/plans/pilot_manifest.json"
OUT0 = ROOT / "docs/plans/santa_dagger_pilot-data"      # seed-0 pilot data (unchanged default)
OUT = OUT0
SEED = 0                                                   # set by --seed (default 0 = original behaviour)
NB = 3000             # BC update batches per fit (identical in every arm and round)
BATCH = 8
SKIP_TRAIN = ("practice_0038", "practice_0046")   # 0038: only 8 targets (no student decision); 0046: 29 s/construct
N_DEMO, N_R1, N_R2 = 4, 4, 4


def configure(seed: int = 0, out=None):
    """Set the seed and output directory.  configure() / configure(0) is exactly the original pilot."""
    global SEED, OUT
    SEED = int(seed)
    OUT = Path(out) if out else (OUT0 if SEED == 0 else ROOT / f"docs/plans/santa_dagger_rep-data/seed{SEED}")
    return SEED, OUT


def manifest():
    m = json.load(open(MAN))
    h = hashlib.sha256(MAN.read_bytes()).hexdigest()[:16]
    return m, h


def puzzles():
    return {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}


def orders():
    m, _ = manifest()
    P = puzzles()
    tr = [i for i in m["splits"]["train"] if i not in SKIP_TRAIN][: N_DEMO + N_R1 + N_R2]
    return ([P[i] for i in tr[:N_DEMO]], [P[i] for i in tr[N_DEMO:N_DEMO + N_R1]], [P[i] for i in tr[N_DEMO + N_R1:]],
            [P[i] for i in m["splits"]["val"]])


def ledger_save(stage, extra=None):
    f = OUT / "cpu_ledger.jsonl"
    with open(f, "a") as fh:
        fh.write(json.dumps({"stage": stage, "phases": sd.LEDGER.as_dict(), "cpu_total": round(time.process_time(), 2),
                             "extra": extra or {}}) + "\n")


def total_cpu_spent():
    f = OUT / "cpu_ledger.jsonl"
    if not f.exists():
        return 0.0
    return sum(json.loads(l)["cpu_total"] for l in open(f) if l.strip())


def new_env(queue=()):
    sim = sd.Sim()
    Env = sd.make_env_class()
    env = Env(sim, list(queue))
    return sim, env, DummyVecEnv([lambda: env])


def strip(rec):
    return {k: v for k, v in rec.items()}


def stage_demo(args):
    demo, _, _, _ = orders()
    sim, env, venv = new_env()
    ex = sd.Expert(sim)
    bc = sd.make_bc(env.observation_space, env.action_space, SEED, batch_size=BATCH)
    tr = sd.make_trainer(venv, bc, OUT / "scratch_common", SEED)
    d = tr._demo_dir_path_for_round()
    d.mkdir(parents=True, exist_ok=True)
    stu = sd.StudentIO(bc.policy)
    if (OUT / "round0_demo.json").exists():       # collection already done: refit only (NB changed after seeing BC underfit demos)
        rec = json.load(open(OUT / "round0_demo.json"))
        rec["refit_NB"] = NB
    else:
        rec = sd.collect_round(sim, ex, env, venv, demo, 1.0, stu, d, 1000 * SEED + 0, 1000 * SEED + 0, "demo_beta1")
    fit_cpu = sd.fit(tr, NB, 1000 * SEED + 100)
    rec["fit_cpu"] = fit_cpu
    torch.save({"policy": bc.policy.state_dict(), "opt": bc.optimizer.state_dict()}, OUT / "common_bc.pt")
    chk = sd.StudentIO(bc.policy)
    rec["bc_argmax_on_demo_states"] = [int(chk.argmax(np.array([x["obs"]], np.float32))[0]) for x in rec["steps"]]
    rec["expert_labels"] = [x["expert"] for x in rec["steps"]]
    json.dump(rec, open(OUT / "round0_demo.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in rec.items() if k not in ("steps",)}))


def load_arm(name, venv, env, rnd: int):
    """Arm trainer for the start of round `rnd` (1 or 2).  Round-0 demos are copied from the common scratch
    (identical initial dataset); optimiser state and weights come from the common checkpoint (rnd 1) or from the
    arm's own post-round-1 checkpoint (rnd 2).  Fits warm-start, as in imitation's DAggerTrainer."""
    bc = sd.make_bc(env.observation_space, env.action_space, SEED, batch_size=BATCH)
    f = OUT / ("common_bc.pt" if rnd == 1 else f"{name}_after_r{rnd - 1}.pt")
    ck = torch.load(f)
    bc.policy.load_state_dict(copy.deepcopy(ck["policy"]))
    bc.optimizer.load_state_dict(copy.deepcopy(ck["opt"]))
    tr = sd.make_trainer(venv, bc, OUT / f"scratch_{name}", SEED)
    d0 = tr._demo_dir_path_for_round(0)
    if not d0.exists():
        shutil.copytree(OUT / "scratch_common" / "demos" / "round-000", d0)
    tr.round_num = rnd
    return tr


def stage_round(args):
    rnd = args.round
    _, r1p, r2p, _ = orders()
    plist = (r1p if rnd == 1 else r2p)[: args.n]
    sim, env, venv = new_env()
    arms = {n: load_arm(n, venv, env, rnd) for n in ("static", "dagger")}
    exp = {n: sd.Expert(sim) for n in arms}                       # own caches: per-arm repeated-label counts
    ck = torch.load(OUT / "common_bc.pt")
    frozen = sd.make_bc(env.observation_space, env.action_space, SEED, batch_size=BATCH).policy
    frozen.load_state_dict(ck["policy"])                           # original student for Static, never updated
    beta = arms["static"].beta_schedule(rnd)
    assert beta == arms["dagger"].beta_schedule(rnd) == [None, 0.5, 0.0][rnd]
    prog = OUT / f"round{rnd}_pairs.jsonl"
    done = {json.loads(l)["j"]: json.loads(l) for l in open(prog)} if prog.exists() else {}
    completed = []
    for j, p in enumerate(plist):
        if j in done:
            completed.append(done[j]); continue
        if total_cpu_spent() + time.process_time() > args.cap:
            print("CPU cap reached; stopping between complete pairs", flush=True); break
        pair = {"j": j, "puzzle": p.id}
        try:
            for name in ("static", "dagger"):     # interleaved per puzzle; identical seeds per (round, puzzle)
                tr = arms[name]
                pol = frozen if name == "static" else tr.policy
                d = tr._demo_dir_path_for_round()
                d.mkdir(parents=True, exist_ok=True)
                r = sd.collect_round(sim, exp[name], env, venv, [p], beta, sd.StudentIO(pol), d, 1000 * SEED + 10 * rnd + j,
                                     1000 * SEED + 10 * rnd + j, f"{name}_r{rnd}", argmax_student=sd.StudentIO(pol))
                pair[name] = r
                print(rnd, j, p.id, name, "labels", r["n_labels"], "cpu", round(r["cpu_actual"], 1), "standalone",
                      round(r["standalone_cpu"], 1), "expert!=anchor", r["expert_not_anchor"], "key", [e["key"] for e in r["episodes"]], flush=True)
            pair["quota_match"] = pair["static"]["n_labels"] == pair["dagger"]["n_labels"]
        except sd.ExpertFailure as e:
            pair["failure"] = repr(e)
            print("EXPERT FAILURE", e, flush=True)
        with open(prog, "a") as fh:
            fh.write(json.dumps(pair) + "\n")
        completed.append(pair)
    ok = [x for x in completed if "failure" not in x]
    if len(ok) < len(plist):
        print(f"round {rnd}: {len(ok)}/{len(plist)} complete pairs", flush=True)
    # fit after the round (both arms: identical number of updates and torch seed)
    fits = {}
    for name in arms:
        fits[name] = sd.fit(arms[name], NB, 1000 * SEED + 100 + rnd)
        bc = arms[name].bc_trainer
        torch.save({"policy": bc.policy.state_dict(), "opt": bc.optimizer.state_dict()}, OUT / f"{name}_after_r{rnd}.pt")
    summ = {"round": rnd, "beta": beta, "puzzles": [x["puzzle"] for x in ok], "fit_cpu": fits,
            "quota_match_all": all(x["quota_match"] for x in ok)}
    if rnd == 1:
        summ["identical_executed"] = all([a["executed"] for a in x["static"]["steps"]] == [a["executed"] for a in x["dagger"]["steps"]] for x in ok)
        summ["identical_states"] = all([a["state"] for a in x["static"]["steps"]] == [a["state"] for a in x["dagger"]["steps"]] for x in ok)
    else:
        s2 = {a["state"] for x in ok for a in x["static"]["steps"]}
        d2 = {a["state"] for x in ok for a in x["dagger"]["steps"]}
        summ.update(states_static=len(s2), states_dagger=len(d2), states_shared=len(s2 & d2),
                    identical_state_sequences=all([a["state"] for a in x["static"]["steps"]] == [a["state"] for a in x["dagger"]["steps"]] for x in ok))
    json.dump(summ, open(OUT / f"round{rnd}_summary.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))
    if rnd == 2:
        for name in arms:
            torch.save({"policy": arms[name].bc_trainer.policy.state_dict()}, OUT / f"{name}_final.pt")


def load_policy(path, env):
    bc = sd.make_bc(env.observation_space, env.action_space, SEED, batch_size=BATCH)
    sdict = torch.load(path)
    bc.policy.load_state_dict(sdict["policy"] if "policy" in sdict else sdict)
    return bc.policy


def stage_eval(args):
    _, _, _, val = orders()
    m, mh = manifest()
    rows_f = OUT / "eval_rows.jsonl"
    done = {json.loads(l)["puzzle"] for l in open(rows_f)} if rows_f.exists() else set()
    sim0, env0, _ = new_env()
    pols = {"bc": load_policy(OUT / "common_bc.pt", env0), "static": load_policy(OUT / "static_final.pt", env0),
            "dagger": load_policy(OUT / "dagger_final.pt", env0)}
    stu = {k: sd.StudentIO(v) for k, v in pols.items()}
    for i, p in enumerate(val):
        if p.id in done:
            continue
        if total_cpu_spent() + time.process_time() > args.cap:
            print("CPU cap reached; stopping between complete puzzles"); break
        c0 = time.process_time()
        sim = sd.Sim()
        rows = []
        sim.trace = set()
        root = sim.root(p)
        end = sim.free_path(root)
        anchor = {"arm": "anchor", "actions": [0] * len(end.key), "physical": end.physical(), "virtual": end.virtual(),
                  "program_hash": end._phys[2], "error": end._phys[1], "standalone_cpu": sim.traced_cpu()}
        rows.append(anchor)
        for arm in ("bc", "static", "dagger"):
            rows.append(dict(evaluate_one(sim, p, stu[arm]), arm=arm))
        if i < args.direct:
            ex = sd.Expert(sim)
            sim.trace = set()
            node = root
            acts = []
            while not node.terminal:
                lab = ex.label(node)
                acts.append(lab["a"])
                node = sim.child(node, lab["a"])
            assert node.physical() <= end.physical(), "direct expert longer than anchor (guarantee violated)"
            rows.append({"arm": "direct_expert", "actions": acts, "physical": node.physical(), "virtual": node.virtual(),
                         "program_hash": node._phys[2], "error": node._phys[1], "standalone_cpu": sim.traced_cpu(),
                         "teacher_cpu": ex.cpu})
        cpu = time.process_time() - c0
        with open(rows_f, "a") as fh:
            for r in rows:
                r.update(puzzle=p.id, split="val", seed=SEED, manifest=mh, phase_cpu_all_arms=round(cpu, 2),
                         failures=0 if r["error"] is None else 1)
            fh.write(json.dumps({"puzzle": p.id, "rows": rows}) + "\n")
        print(p.id, {r["arm"]: r["physical"] for r in rows}, "cpu", round(cpu, 1), flush=True)


def paired(a, b, ids):
    """savings of arm a relative to arm b (b - a): positive = a shorter.  W/T/L for a, drop-largest, bootstrap."""
    d = np.array([b[i] - a[i] for i in ids], float)
    w, t, l = int((d > 0).sum()), int((d == 0).sum()), int((d < 0).sum())
    k = int(np.argmax(d)) if len(d) else 0
    drop = float(d.sum() - d[k]) if len(d) and d[k] > 0 else float(d.sum())
    rng = np.random.default_rng(0)
    bs = [d[rng.integers(0, len(d), len(d))].sum() for _ in range(5000)] if len(d) else [0.0]
    return {"n": len(d), "W": w, "T": t, "L": l, "savings": float(d.sum()), "savings_drop_largest_win": drop,
            "boot95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
            "largest_win": [ids[k], float(d[k])] if len(d) else None,
            "largest_loss": [ids[int(np.argmin(d))], float(d.min())] if len(d) else None}


def stage_analyze(args):
    import lzma
    rows = [json.loads(l) for l in open(OUT / "eval_rows.jsonl")]
    by = {}
    for r in rows:
        for x in r["rows"]:
            by.setdefault(x["arm"], {})[x["puzzle"]] = x
    ids = sorted(by["anchor"])
    L = {a: {i: v[i]["physical"] for i in v} for a, v in by.items()}
    out = {"n_val": len(ids), "totals": {a: sum(L[a][i] for i in ids) for a in L if all(i in L[a] for i in ids)}}
    out["pairs"] = {}
    for a, b in (("dagger", "static"), ("dagger", "bc"), ("static", "bc"), ("dagger", "anchor"), ("static", "anchor"),
                 ("bc", "anchor")):
        out["pairs"][f"{a}_vs_{b}"] = paired(L[a], L[b], ids)
    if "direct_expert" in L:
        dids = sorted(L["direct_expert"])
        out["direct_subset"] = {"ids": dids, **{a: sum(L[a][i] for i in dids) for a in ("anchor", "bc", "static", "dagger", "direct_expert")},
                                "expert_vs_anchor": paired(L["direct_expert"], L["anchor"], dids)}
    out["same_actions"] = {a: {i: by[a][i]["actions"] for i in ids} for a in by if a != "direct_expert"}
    out["actions_identical_dagger_static"] = sum(by["dagger"][i]["actions"] == by["static"][i]["actions"] for i in ids)
    out["actions_identical_dagger_bc"] = sum(by["dagger"][i]["actions"] == by["bc"][i]["actions"] for i in ids)
    out["actions_identical_static_bc"] = sum(by["static"][i]["actions"] == by["bc"][i]["actions"] for i in ids)
    out["anchor_actions_taken_nonzero"] = {a: sum(1 for i in ids for x in by[a][i]["actions"] if x != 0) for a in ("bc", "static", "dagger")}
    out["cpu"] = {a: {"standalone_sum": sum(by[a][i]["standalone_cpu"] for i in ids if i in by[a]),
                      "student_inference": sum(by[a][i].get("student_inference_cpu", 0) for i in ids if i in by[a])} for a in by}
    # zero-CPU cross-check of the anchor arm against the committed R1 control rows (K=128, rule k128)
    ctrl = {}
    for l in lzma.open(ROOT / "docs/plans/rank_exchange/rank_baseline_controls_v1.jsonl.xz", "rt"):
        r = json.loads(l)
        if r["arm"] == "anchor" and r["rule"] == "k128":
            ctrl[r["puzzle"]] = r["physical"]
    out["anchor_vs_R1_control"] = {"matched": [i for i in ids if ctrl.get(i) == L["anchor"][i]],
                                   "mismatched": [[i, ctrl.get(i), L["anchor"][i]] for i in ids if i in ctrl and ctrl[i] != L["anchor"][i]],
                                   "not_in_controls": [i for i in ids if i not in ctrl]}
    json.dump(out, open(OUT / "analysis.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "same_actions"}, indent=1))


def evaluate_one(sim, p, student):
    c0 = time.process_time()
    r = sd.evaluate_student(sim, p, student)
    r["actual_cpu_incl_cache"] = time.process_time() - c0
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["demo", "round", "eval", "analyze"])
    ap.add_argument("--cap", type=float, default=1250.0, help="cumulative CPU cap for this stage (ledger + this process)")
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--n", type=int, default=4, help="puzzles in the round (same in both arms)")
    ap.add_argument("--direct", type=int, default=0, help="direct-expert evaluation on the first N validation puzzles")
    ap.add_argument("--seed", type=int, default=0, help="student/BC/collection seed (0 = original pilot)")
    ap.add_argument("--out", type=str, default=None, help="output directory (default: the original pilot-data dir for seed 0)")
    a = ap.parse_args()
    configure(a.seed, a.out)
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        {"demo": stage_demo, "round": stage_round, "eval": stage_eval, "analyze": stage_analyze}[a.stage](a)
    finally:
        ledger_save(a.stage if a.stage != "round" else f"round{a.round}")
