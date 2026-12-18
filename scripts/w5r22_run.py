#!/usr/bin/env python
"""R2.2 runner: R2.1 base spec plus the owner amendment (offline cap 40 CPU-s, keep all nine parents, singleton and
timeout handling, 3,600 CPU-s ceiling). Reuses the pinned R2.1 library code (src/santa/w5r_*.py, unchanged) and the
R2.1 runner helpers; all outputs go to docs/plans/w5r22_data/. Subcommands: fixtures, freeze, verify-cache,
collect-fit, check, report.

Lane: taskset -c 1, OMP/NUMBA/OPENBLAS threads 1, PYTHONHASHSEED=0, PYTHONPATH=src. One process at a time."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import w5r_run as R                      # R2.1 helpers (ledger, guard, split); its globals are re-pointed below

DATA = ROOT / "docs/plans/w5r22_data"
OLD = ROOT / "docs/plans/w5r_data"
MANIFEST = ROOT / "docs/plans/w5r22_manifest.json"
CAPS = {"offline": 2100.0, "checks": 1200.0, "tests": 300.0}
TOTAL = 3600.0
OFFLINE_CAP = 40.0
ONLINE_CAP = 40.0
R.DATA, R.LEDGER, R.CAPS, R.TOTAL = DATA, DATA / "ledger.jsonl", CAPS, TOTAL
BudgetExhausted = R.BudgetExhausted
CODE_FILES = ["src/santa/w5r_features.py", "src/santa/w5r_collect.py", "src/santa/w5r_rank.py", "src/santa/w5r_policy.py",
              "scripts/w5r_run.py", "scripts/w5r22_run.py", "tests/test_w5r_features.py", "tests/test_w5r_rank.py",
              "tests/test_w5r_collect.py", "tests/test_w5r22_amend.py"]
PINNED = ["src/santa/w5_contract.py", "src/santa/w5_loop.py", "src/santa/w5_generate.py",
          "docs/plans/r22_specs/w5r21-spec@5ea2a4b.md", "docs/plans/r22_specs/owner-comment-7827536766.md",
          "docs/plans/r22_specs/owner-comment-7828208525.md"]


def sha256_file(p):
    return hashlib.sha256(open(ROOT / p, "rb").read()).hexdigest()


def load_manifest():
    m = json.load(open(MANIFEST))
    for f, h in {**m["code_files"], **m["pinned_files"]}.items():
        assert sha256_file(f) == h, f"changed after freeze: {f}"
    return m


def lane_env():
    for k, v in R.LANE_ENV.items():
        assert os.environ.get(k) == v, f"lane env {k}"


# ----------------------------------------------------------------------------------------------- fixtures / freeze
def cmd_fixtures(a):
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    rc = subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_w5r_features.py",
                          "tests/test_w5r_rank.py", "tests/test_w5r_collect.py", "tests/test_w5r22_amend.py"], cwd=ROOT)
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime) + time.process_time()
    R.ledger_add("tests", "pytest_w5r_w5r22", cpu, {"rc": rc})
    print(f"tests CPU {cpu:.2f}s rc={rc}")
    sys.exit(rc)


def git(*a):
    return subprocess.check_output(["git", "-C", str(ROOT), *a], text=True).strip()


def cmd_freeze(a):
    lane_env()
    fit, puzzles, _ = R.load_fit_puzzles()
    train, checks, fams = R.derive_split(fit, puzzles)
    old = json.load(open(OLD.parent / "w5r_manifest.json"))
    assert old["ids"]["train"] == train and old["ids"]["checks"] == checks, "IDs differ from R2.1"
    sha = git("rev-parse", "HEAD")
    dirty = [l for l in git("status", "--porcelain").splitlines() if any(l[3:].startswith(f) for f in CODE_FILES + PINNED[:3])]
    assert not dirty, dirty
    import numpy
    cmds = ["python3 scripts/w5r22_run.py fixtures", "python3 scripts/w5r22_run.py freeze",
            "python3 scripts/w5r22_run.py verify-cache", "python3 scripts/w5r22_run.py collect-fit --stage round0",
            "python3 scripts/w5r22_run.py collect-fit --stage round12", "python3 scripts/w5r22_run.py check",
            "python3 scripts/w5r22_run.py report"]
    m = {"lane": "R", "spec": "R2.2 = R2.1 base spec + owner amendment 7827536766, dispatch 7828208525",
         "dispatch_key": "santa-pr1-r22-rollout-v1", "status": "FROZEN", "branch": "parallel/w5-rollout-r22",
         "base_commit": "b716f950695fcfc8be0bc779f694390600c80145", "r21_code_sha": old["code_sha"], "code_sha": sha,
         "code_files": {f: sha256_file(f) for f in CODE_FILES}, "pinned_files": {f: sha256_file(f) for f in PINNED},
         "r21_manifest_hash": old["manifest_hash"],
         "env": {"python": sys.version.split()[0], "numpy": numpy.__version__, "lane_env": R.LANE_ENV,
                 "taskset": "taskset -c 1 (core 1; R0 on core 2, T2 on core 3)", "dtype": "float64"},
         "ids": old["ids"], "trace_parent": old["trace_parent"],
         "budgets_cpu_s": {"total": TOTAL, **CAPS, "offline_includes": "cache verification, collection, fitting, cold starts",
                           "offline_completion_cap": OFFLINE_CAP, "online_arm_cap_per_puzzle": ONLINE_CAP,
                           "online_note": "baseline B included; counts inference, generation, features, allocation and replay",
                           "enforcement": "remaining budget checked before every fresh completion and every online run; no borrowing, no extension",
                           "historical_r21_cpu_s": 254.77, "historical_note": "reported separately, never charged to R2.2"},
         "amendments": {
             "1": "offline cap 40 CPU-s; reconfirm 0046 baseline completes (incumbent 254); recheck the 24 cached R2.1 witnesses by key recomputation (parent, prefix, commits, covers, ordered action, config hash), witness sha, check_program replay and length, plus one spot recompute; reuse verified matches only; timeout entry invalidated",
             "2": "all nine parents kept; singleton root = zero pairs, sole plan executed, next menu regenerated; timeout = missing supervision, never a loss; missing paired comparisons excluded symmetrically at the affected depth only; fitting stops only if a multi-option root lacks a verified baseline or the 2-win/2-loss gate fails",
             "3": "both revisits, paired S/D, features, optimizer, four sealed checks unchanged; online arms 40 CPU-s each",
             "4": "3,600 CPU-s total: 2,100 offline, 1,200 checks, 300 tests and reporting"},
         "commands": cmds, "formulas": old["formulas"],
         "caveats": ["rollout labels are conditional on the builder and never certificates", "exploratory screen; no portfolio claim",
                     "Completion and generator memos are shared in-process"]}
    m["manifest_hash"] = hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()
    if MANIFEST.exists():
        raise SystemExit("manifest exists")
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True))
    R.ledger_add("tests", "freeze", time.process_time())
    print(json.dumps(m["ids"]["train"]), json.dumps(m["ids"]["checks"]), sha)


# ----------------------------------------------------------------------------------------------- cache verification
def cmd_verify(a):
    from santa import w5_contract as W
    from santa.verify import check_program
    from santa.w5r_collect import ProdEnv, QStore
    lane_env()
    m = load_manifest()
    train = m["ids"]["train"]
    fit, puzzles, inc = R.load_fit_puzzles()
    env = ProdEnv(puzzles)
    dst = DATA / "qcache.jsonl"
    if dst.exists():
        raise SystemExit("verified cache already exists")
    (DATA / "witness").mkdir(parents=True, exist_ok=True)
    old = [json.loads(l) for l in open(OLD / "qcache.jsonl")]
    by_parent = {}
    for r in old:
        by_parent.setdefault(r["parent"], []).append(r)
    verified, rejected = [], []
    guard = R.make_guard("offline")
    for par in train:
        root = W.root_state(puzzles[par])
        menu = env.menu(root)
        aids = {__import__("santa.w5r_features", fromlist=["action_id"]).action_id(p): p for p in menu}
        for r in by_parent.get(par, []):
            why = None
            if r["status"] != "ok":
                why = f"invalidated: status {r['status']} ({r.get('error')})"
            elif r["action_id"] not in aids:
                why = "action not in regenerated root menu"
            else:
                plan = aids[r["action_id"]]
                if QStore.key(env, root, plan) != r["key"]:
                    why = "key mismatch (prefix/commits/covers/action/config)"
                else:
                    wp = OLD / "witness" / (r["program_sha"][:16] + ".json")
                    try:
                        prog = [tuple(i) for i in json.load(open(wp))]
                        if W.program_sha(prog) != r["program_sha"]:
                            why = "witness sha mismatch"
                        elif check_program(puzzles[par], prog) != r["length"]:
                            why = "witness replay length mismatch"
                    except Exception as e:
                        why = f"witness unreadable: {e}"
            (rejected if why else verified).append({**r, "reject": why} if why else r)
    # spot recompute on the cheapest verified entry (independent completion, same inputs)
    spot = None
    cheap = min((r for r in verified), key=lambda r: r["cpu"])
    guard(OFFLINE_CAP)
    root = W.root_state(puzzles[cheap["parent"]])
    plan = next(p for p in env.menu(root) if __import__("santa.w5r_features", fromlist=["x"]).action_id(p) == cheap["action_id"])
    from santa.w5r_collect import cpu_cap
    t0 = time.process_time()
    with cpu_cap(OFFLINE_CAP):
        succ = W.apply(root, plan)
        end = succ if succ.done else env.complete(succ)
        _, info = W.finish(puzzles[cheap["parent"]], end)
    spot = {"parent": cheap["parent"], "action_id": cheap["action_id"][:12], "cached_len": cheap["length"],
            "recomputed_len": info["replayed_len"], "sha_match": info["program_sha"] == cheap["program_sha"],
            "cpu": round(time.process_time() - t0, 2)}
    if not (spot["cached_len"] == spot["recomputed_len"] and spot["sha_match"]):
        raise SystemExit(f"spot recompute mismatch: {spot}")
    with open(dst, "w") as f:
        for r in verified:
            f.write(json.dumps({**r, "origin": "r21_verified"}, sort_keys=True) + "\n")
            sh = r["program_sha"][:16] + ".json"
            shutil.copy(OLD / "witness" / sh, DATA / "witness" / sh)
    rep = {"verified": len(verified), "rejected": [{k: r[k] for k in ("parent", "action_id", "status", "reject")} for r in rejected],
           "spot_recompute": spot, "historical_r21_cpu_s": 254.77,
           "verified_cached_cpu_s": round(sum(r["cpu"] for r in verified), 2), "cpu_this_process": round(time.process_time(), 2)}
    (DATA / "cache_verification.json").write_text(json.dumps(rep, indent=1))
    R.ledger_add("offline", "verify_cache", time.process_time(), {"verified": len(verified), "rejected": len(rejected)})
    print(json.dumps(rep, indent=1))


# ----------------------------------------------------------------------------------------------- collect-fit
def cmd_collect(a):
    from santa import w5_contract as W
    from santa.w5r_collect import (ProdEnv, QStore, pairs_from_round0, pairs_from_rows, retain, root_menus, round0_visit,
                                   visit, x_rows_for_scale)
    from santa.w5r_features import make_scale
    from santa.w5r_policy import Policy
    from santa.w5r_rank import PairSet, fit, load_checkpoint, save_checkpoint
    lane_env()
    m = load_manifest()
    train, code_sha = m["ids"]["train"], m["code_sha"]
    fit_ids, puzzles, inc = R.load_fit_puzzles()
    (DATA / "witness").mkdir(parents=True, exist_ok=True)
    (DATA / "ckpt").mkdir(parents=True, exist_ok=True)
    assert (DATA / "qcache.jsonl").exists(), "run verify-cache first"
    env = ProdEnv(puzzles)
    store = QStore(DATA / "qcache.jsonl", DATA / "witness")
    store.guard = R.make_guard("offline")
    status = {"stage": a.stage, "partial": False, "blocked": None}
    try:
        menus = root_menus(env, train)
        scale_p = DATA / "scale.json"
        if scale_p.exists():
            scale = np.array([float.fromhex(x) for x in json.load(open(scale_p))["scale_hex"]])
        else:
            scale = make_scale(x_rows_for_scale(env, menus))
            scale_p.write_text(json.dumps({"scale_hex": R.hexarr(scale), "scale": [float(x) for x in scale]}, indent=1))
        old_scale = json.load(open(OLD / "scale.json"))["scale_hex"]
        status["scale_equals_r21"] = old_scale == json.load(open(scale_p))["scale_hex"]
        if a.stage == "round0":
            rows = []
            for par in train:
                try:
                    rows.append(round0_visit(env, store, par, scale, cap=OFFLINE_CAP))
                except BudgetExhausted as e:
                    status.update(partial=True, blocked=f"round 0 stopped at {par}: {e}")
                    break
            with open(DATA / "visits_r0.jsonl", "w") as f:
                for r in rows:
                    f.write(json.dumps(r, sort_keys=True) + "\n")
            if status["partial"]:
                return
            tab, better, worse, valid = [], 0, 0, True
            for r in rows:
                q = r["queried"]
                b, alts = q[0], q[1:]
                multi = len(r["menu"]) > 1
                bad_base = b["status"] != "ok"
                if bad_base and multi:
                    valid = False
                bl = b["length"]
                imp = (not bad_base) and any(x["status"] == "ok" and x["length"] < bl for x in alts)
                wr = (not bad_base) and any(x["status"] == "ok" and x["length"] > bl for x in alts)
                better += imp
                worse += wr
                tab.append({"parent": r["parent"], "menu_size": len(r["menu"]), "baseline_len": bl,
                            "baseline_status": b["status"], "baseline_provenance": b["provenance"],
                            "alt_lens": [x["length"] for x in alts], "alt_status": [x["status"] for x in alts],
                            "improves": imp, "worse": wr, "singleton": not multi,
                            "baseline_matches_incumbent": b.get("witness") == inc[r["parent"]]["program_sha"]})
            gate = valid and better >= 2 and worse >= 2
            (DATA / "round0_sign_table.json").write_text(json.dumps(
                {"rows": tab, "parents_improving": better, "parents_worse": worse,
                 "multi_option_baselines_valid": valid, "gate_pass": gate}, indent=1))
            print("sign", json.dumps(tab), better, worse, "gate", gate)
            status["gate"] = gate
            if not gate:
                status["blocked"] = "round-0 gate failed; no fit"
            else:
                pairs = [p for r in rows for p in pairs_from_round0(r)]
                ps = PairSet(pairs, allowed_parents=train)
                w, hist = fit(ps)
                ck = save_checkpoint(DATA / "ckpt/w0.json", w, scale, [0], ps.hash(), env.cfg_hash, hist, code_sha,
                                     {"n_pairs": len(pairs), "arm": "shared"})
                print("w0", ck["checkpoint_hash"][:12], np.round(w, 3).tolist(), "pairs", len(pairs))
        else:
            ck0, w0, sc0 = load_checkpoint(DATA / "ckpt/w0.json")
            assert np.allclose(sc0, scale)
            rows0 = [json.loads(l) for l in open(DATA / "visits_r0.jsonl")]
            pairs0 = [p for r in rows0 for p in pairs_from_round0(r)]
            cur = {"S": (w0, ck0["checkpoint_hash"]), "D": (w0, ck0["checkpoint_hash"])}
            kept = {"S": [], "D": []}
            for r in (1, 2):
                rows = {"S": [], "D": []}
                done = []
                for par in train:
                    pend = {}
                    try:
                        for arm in ("S", "D"):
                            w, h = cur[arm]
                            pend[arm] = visit(env, store, par, arm, r, Policy(w, scale), h, cap=OFFLINE_CAP)[0]
                    except BudgetExhausted as e:
                        status.update(partial=True, blocked=f"round {r} stopped at {par}: {e}")
                        break
                    for arm in ("S", "D"):
                        rows[arm] += pend[arm]
                    done.append(par)
                rc = retain(rows["S"], rows["D"])
                for arm in ("S", "D"):
                    with open(DATA / f"visits_r{r}_{arm}.jsonl", "w") as f:
                        for x in rows[arm]:
                            f.write(json.dumps(x, sort_keys=True) + "\n")
                    kept[arm] += pairs_from_rows(rows[arm])
                print(f"round {r}: parents {len(done)}", rc, flush=True)
                status[f"round{r}_parents"] = done
                status[f"round{r}_retention"] = rc
                if status["partial"]:
                    break
                for arm in ("S", "D"):
                    ps = PairSet(pairs0 + kept[arm], allowed_parents=train)
                    w, hist = fit(ps)
                    ck = save_checkpoint(DATA / f"ckpt/{arm}_w{r}.json", w, scale, list(range(r + 1)), ps.hash(), env.cfg_hash,
                                         hist, code_sha, {"n_pairs": len(ps.pairs), "arm": arm})
                    cur[arm] = (w, ck["checkpoint_hash"])
                    print(arm, f"w{r}", ck["checkpoint_hash"][:12], np.round(w, 3).tolist(), "pairs", len(ps.pairs), flush=True)
    except BudgetExhausted as e:
        status.update(partial=True, blocked=str(e))
    finally:
        cpu = time.process_time()
        status.update(store_counts=store.counts, cpu=round(cpu, 2), menu_dropped=env.menu_dropped, gen_stats=env.gen.stats)
        (DATA / f"status_{a.stage}.json").write_text(json.dumps(status, indent=1, default=str))
        R.ledger_add("offline", f"collect_{a.stage}", cpu, {"counts": store.counts})
        print("status", json.dumps(status, default=str))


# ----------------------------------------------------------------------------------------------- checks
def cmd_check(a):
    from santa.w5r_collect import ProdEnv, online_run
    from santa.w5r_policy import Policy, Uniform
    from santa.w5r_rank import load_checkpoint
    lane_env()
    m = load_manifest()
    checks = m["ids"]["checks"]
    fit_ids, puzzles, inc = R.load_fit_puzzles()
    ck = {}
    for name, fn in (("S2", "S_w2"), ("D2", "D_w2")):
        c, w, sc = load_checkpoint(DATA / f"ckpt/{fn}.json")
        ck[name] = Policy(w, sc, name, c["checkpoint_hash"])
        ck[name + "_hash"] = c["checkpoint_hash"]
    out = DATA / "checks_results.json"
    if out.exists():
        raise SystemExit("checks already run: one run only")
    (DATA / "checks_checkpoint_hashes.json").write_text(json.dumps({"S2": ck["S2_hash"], "D2": ck["D2_hash"]}, indent=1))
    env = ProdEnv(puzzles)
    guard = R.make_guard("checks")
    results = {"parents": {}, "hashes": {"S2": ck["S2_hash"], "D2": ck["D2_hash"]}, "cap_per_arm_s": ONLINE_CAP}
    status = {"partial": False}
    try:
        for par in checks:
            res = {}
            guard(ONLINE_CAP)
            B = online_run(env, par, None, ctl_len=inc[par]["len"], cap=ONLINE_CAP, steps=0)
            B["incumbent_len"] = inc[par]["len"]
            B["matches_incumbent"] = B.get("program_sha") == inc[par].get("program_sha")
            res["B"] = B
            ctl = B["length"] if B["length"] is not None else inc[par]["len"]
            arms = [("U0", Uniform(0), 2), ("U1", Uniform(1), 2), ("U2", Uniform(2), 2), ("S2", ck["S2"], 2),
                    ("D2", ck["D2"], 2), ("D-root", ck["D2"], 1)]
            for name, pol, steps in arms:
                guard(ONLINE_CAP)
                chooser = (lambda s, mn, k, pol=pol: pol.decide(s, mn, k)) if isinstance(pol, Uniform) else \
                          (lambda s, mn, k, pol=pol: pol.decide(s, mn))
                res[name] = online_run(env, par, chooser, ctl_len=ctl, cap=ONLINE_CAP, steps=steps)
                print(par, name, res[name]["length"], res[name]["status"], res[name]["cpu"], flush=True)
            results["parents"][par] = res
    except BudgetExhausted as e:
        status.update(partial=True, blocked=str(e))
    finally:
        results["status"] = status
        out.write_text(json.dumps(results, indent=1, default=str))
        R.ledger_add("checks", "check", time.process_time(), {"status": status})
        print("checks CPU", round(time.process_time(), 2), status)


def cmd_report(a):
    from w5r_report import build
    build(DATA, load_manifest(), ROOT)
    R.ledger_add("tests", "report_tables", time.process_time())


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("fixtures", "freeze", "verify-cache", "check", "report"):
        sp.add_parser(n)
    p = sp.add_parser("collect-fit")
    p.add_argument("--stage", choices=["round0", "round12"], required=True)
    a = ap.parse_args()
    {"fixtures": cmd_fixtures, "freeze": cmd_freeze, "verify-cache": cmd_verify, "collect-fit": cmd_collect,
     "check": cmd_check, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
