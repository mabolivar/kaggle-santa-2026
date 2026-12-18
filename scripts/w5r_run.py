#!/usr/bin/env python
"""R2.1 rollout-supervised DAgger runner. Subcommands: freeze, fixtures, profile, collect-fit, check, report, wrap.

Environment (lane): taskset -c 1, OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
PYTHONPATH=src. One process at a time. Every process appends its own CPU to docs/plans/w5r_data/ledger.jsonl.
Spec: docs/plans/parallel_specs/w5r21-spec@5ea2a4b.md. Exploratory fit-only diagnostic; no score claim."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
csv.field_size_limit(10**8)

DATA = ROOT / "docs/plans/w5r_data"
MANIFEST = ROOT / "docs/plans/w5r_manifest.json"
W5_MANIFEST = ROOT / "docs/plans/w5_manifest.json"
LEDGER = DATA / "ledger.jsonl"
CAPS = {"fixtures": 60.0, "train": 780.0, "checks": 300.0, "report": 60.0}
TOTAL = 1200.0
DEBUG = ["practice_0058", "practice_0106", "practice_0038"]
CODE_FILES = ["src/santa/w5r_features.py", "src/santa/w5r_collect.py", "src/santa/w5r_rank.py",
              "src/santa/w5r_policy.py", "scripts/w5r_run.py", "tests/test_w5r_features.py",
              "tests/test_w5r_rank.py", "tests/test_w5r_collect.py"]
PINNED = ["src/santa/w5_contract.py", "src/santa/w5_loop.py", "src/santa/w5_generate.py",
          "docs/plans/parallel_specs/w5r21-spec@5ea2a4b.md"]
LANE_ENV = {"OMP_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "PYTHONHASHSEED": "0"}
TRACE_RULE = "first train parent in manifest order"


class BudgetExhausted(Exception):
    pass


def sha256_file(p):
    return hashlib.sha256(open(ROOT / p, "rb").read()).hexdigest()


def git(*a):
    return subprocess.check_output(["git", "-C", str(ROOT), *a], text=True).strip()


# ----------------------------------------------------------------------------------------------- ledger
def ledger_add(phase, label, cpu, extra=None, path=None):
    rec = {"phase": phase, "label": label, "cpu_s": round(cpu, 3), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if extra:
        rec.update(extra)
    p = path or LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def ledger_total(phase=None, path=None):
    p = path or LEDGER
    if not p.exists():
        return 0.0
    return sum(json.loads(l)["cpu_s"] for l in open(p) if l.strip() and (phase is None or json.loads(l)["phase"] == phase))


def self_cpu():
    return time.process_time()


def make_guard(phase, ledger_path=None):
    def guard(cap):
        spent = ledger_total(phase, ledger_path) + self_cpu()
        if spent + cap > CAPS[phase] or ledger_total(None, ledger_path) + self_cpu() + cap > TOTAL:
            raise BudgetExhausted(f"{phase}: spent {spent:.1f}s, next completion could take {cap}s, cap {CAPS[phase]}")
    return guard


# ----------------------------------------------------------------------------------------------- split
def load_fit_puzzles():
    """Read only the 16 fit parents of the dev_split. Other practice rows are skipped unparsed."""
    from santa.io import Puzzle
    wm = json.load(open(W5_MANIFEST))
    fit = wm["parents"]["dev_split"]["fit"]
    want = set(fit)
    out = {}
    with open(ROOT / "data/practice_puzzles.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in want:
                out[row["id"]] = Puzzle(id=row["id"], starting_values=tuple(json.loads(row["starting_values"])),
                                        targets=tuple(json.loads(row["targets"])), value_limit=int(row["value_limit"]),
                                        registers=int(row.get("registers") or 48), family=row["family"],
                                        design_tier=row["design_tier"])
    assert set(out) == want
    return fit, out, wm["parents"]["incumbent"]["per_parent"]


def derive_split(fit, puzzles):
    rest = [i for i in fit if i not in DEBUG]
    fams = []
    for i in fit:
        if puzzles[i].family not in fams:
            fams.append(puzzles[i].family)
    checks = []
    for fam in fams:
        ids = [i for i in rest if puzzles[i].family == fam]
        assert ids, fam
        checks.append(ids[-1])
    checks = [i for i in fit if i in checks]                   # manifest order
    train = [i for i in rest if i not in checks]
    assert len(DEBUG) == 3 and len(train) == 9 and len(checks) == 4
    assert not (set(DEBUG) & set(train)) and not (set(DEBUG) & set(checks)) and not (set(train) & set(checks))
    assert {puzzles[i].family for i in checks} == set(fams) and len(fams) == 4
    return train, checks, fams


# ----------------------------------------------------------------------------------------------- freeze
def cmd_freeze(a):
    for k, v in LANE_ENV.items():
        assert os.environ.get(k) == v, f"lane env {k}"
    t0 = self_cpu()
    fit, puzzles, _ = load_fit_puzzles()
    train, checks, fams = derive_split(fit, puzzles)
    sha = git("rev-parse", "HEAD")
    dirty = [l for l in git("status", "--porcelain").splitlines() if any(l[3:].startswith(f) for f in CODE_FILES + PINNED[:3])]
    assert not dirty, f"code not committed: {dirty}"
    import numpy
    m = {
        "lane": "R", "spec": "R2.1", "spec_sha256": sha256_file(PINNED[3]), "status": "FROZEN",
        "purpose": "exploratory fit-only diagnostic; cannot establish a portfolio score; portfolio target 151941 -> <=136746 is fixed",
        "branch": "parallel/w5-rollout", "base_commit": "46f1a477c271db27ea21fa43ffcd9932d56b6846", "code_sha": sha,
        "code_files": {f: sha256_file(f) for f in CODE_FILES},
        "pinned_files": {f: sha256_file(f) for f in PINNED},
        "env": {"python": sys.version.split()[0], "numpy": numpy.__version__, "lane_env": LANE_ENV,
                "taskset": "taskset -c 1", "dtype": "float64"},
        "ids": {"debug": DEBUG, "train": train, "checks": checks,
                "families": {i: puzzles[i].family for i in fit}, "check_rule": "per family the last non-debug fit parent in manifest order",
                "source": "docs/plans/w5_manifest.json parents.dev_split.fit"},
        "trace_parent": {"rule": TRACE_RULE, "id": train[0]},
        "disclosure": "w5_manifest.pre_freeze_touch: the coordinator ran always-baseline reproduction and stub plumbing on "
                      "practice_0038, practice_0120 (a check parent, kept) and practice_0091. No R outcome on any train or check parent before this freeze.",
        "generator": {"class": "w5_generate.GroupGenerator()", "args": "default", "menu_max": 8},
        "budgets_cpu_s": {**CAPS, "total": TOTAL, "teacher_completion_cap": 15, "online_run_cap": 10,
                          "B_run_cap": 15, "note": "B (unchanged builder) uses the 15 s completion cap so the control is never lost"},
        "formulas": {
            "features": "w5r-features-v1 (12 features, spec section 3); z=clip((f-f_baseline)/scale,-5,5); scale from the nine round-0 train root menus, nonbaseline candidates",
            "score": "s(a)=z(a).w, baseline identically 0",
            "loss": "mean over parents of mean over visits of mean over strict pairs of logaddexp(0,-w.d) + 0.05*sum(w^2)",
            "visit_definition": "one visit = one (round, arm, depth) snapshot of a parent; round 0 is one shared visit per parent with up to 3 pairs",
            "fit": {"steps": 400, "lr": 0.003, "init": "zeros", "l2_grad": "0.1*w once after averaging", "refit_from_zero": True},
            "choice": "highest score strictly above 1e-12 else baseline; nonbaseline ties within 1e-12 of max -> smallest (plan_id, action_id)",
            "menu_order": "baseline first, others sorted by (plan_id, action_id); action_id = SHA256([plan_id, sorted(covers)])",
            "hash": "SHA256 of compact sorted-key JSON; challenger order ascending H([0,round,parent,state_key,action_id,'query'])",
            "mix": "round 1: D executes proposal iff first byte of H([0,1,parent,'mix']) >= 128, else baseline; round 2: D always proposal; S always baseline",
            "gate": "round 0: strict improvement over baseline on >=2 distinct train parents AND strictly worse alternative on >=2; baseline valid at all roots",
            "uniform": "U picks smallest SHA256([seed,parent,step,action_id,'uniform']) over the legal menu including baseline; seeds 0,1,2; mean reported",
            "advancement": "spec section 7 last bullet",
        },
        "arms": {"checks": ["B", "U0", "U1", "U2", "S2", "D2", "D-root"]},
        "caveats": ["rollout labels are conditional on the builder and are never certificates",
                    "Completion and generator memos are shared in-process: later runs of the same process may hit them; CPU is process-charged",
                    "pytest and fixtures/profile cold starts are ledgered under phase fixtures"],
    }
    m["manifest_hash"] = hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()
    if MANIFEST.exists():
        raise SystemExit("manifest exists: refusing to overwrite")
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True))
    ledger_add("fixtures", "freeze", self_cpu() - t0 + t0)
    print(json.dumps(m["ids"], indent=1))


def load_manifest():
    m = json.load(open(MANIFEST))
    for f, h in m["code_files"].items():
        assert sha256_file(f) == h, f"code changed after freeze: {f}"
    for f, h in m["pinned_files"].items():
        assert sha256_file(f) == h, f"pinned file changed: {f}"
    return m


# ----------------------------------------------------------------------------------------------- wrap / fixtures
def cmd_wrap(a):
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    rc = subprocess.call(a.cmd)
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime) + self_cpu()
    ledger_add(a.phase, a.label, cpu, {"rc": rc, "cmd": " ".join(a.cmd)})
    print(f"CPU {cpu:.2f}s rc={rc}")
    sys.exit(rc)


def cmd_profile(a):
    """Pre-freeze plumbing on DEBUG parents only; outputs to a scratch dir, never the official data dir."""
    from santa import w5_contract as W
    from santa.w5r_collect import ProdEnv, QStore, online_run, pairs_from_rows, retain, round0_visit, visit
    from santa.w5r_features import NF
    from santa.w5r_policy import Policy
    from santa.w5r_rank import PairSet, fit
    t0 = self_cpu()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fit_ids, puzzles, inc = load_fit_puzzles()
    assert all(p in DEBUG for p in a.parents), "profile may only touch debug parents"
    env = ProdEnv(puzzles)
    store = QStore(None, None)
    store.guard = make_guard("fixtures")
    prof = {}
    for par in a.parents:
        tp = self_cpu()
        root = W.root_state(puzzles[par])
        menu = env.menu(root)
        t_menu = self_cpu() - tp
        scale = np.ones(NF)
        tp = self_cpu()
        row = round0_visit(env, store, par, scale)
        t_r0 = self_cpu() - tp
        pol = Policy(np.full(NF, 0.1), scale)
        tp = self_cpu()
        rs, _ = visit(env, store, par, "D", 2, pol, "dbg")
        t_v = self_cpu() - tp
        tp = self_cpu()
        r = online_run(env, par, lambda s, m, k: pol.decide(s, m), ctl_len=inc[par]["len"])
        t_o = self_cpu() - tp
        prof[par] = {"menu_size": len(menu), "root_menu_cpu": round(t_menu, 2), "round0_visit_cpu": round(t_r0, 2),
                     "visit_cpu": round(t_v, 2), "online_cpu": round(t_o, 2), "online": {k: r[k] for k in ("status", "length", "cpu")},
                     "queried": [(q["index"], q["length"], q["cpu"]) for q in row["queried"]],
                     "incumbent": inc[par]["len"], "rows": [{k: v for k, v in x.items() if k in ("depth", "proposal_status", "pair", "complete")} for x in rs]}
        print(par, json.dumps(prof[par])[:600])
    (out / "profile.json").write_text(json.dumps(prof, indent=1, default=str))
    cpu = self_cpu() - t0
    ledger_add("fixtures", "profile_debug_" + "_".join(a.parents), cpu + t0)
    print("profile CPU", round(cpu + t0, 2))


# ----------------------------------------------------------------------------------------------- collect-fit
def hexarr(x):
    return [float(v).hex() for v in x]


def cmd_collect(a):
    from santa import w5_contract as W
    from santa.w5r_collect import (ProdEnv, QStore, pairs_from_rows, retain, round0_visit, pairs_from_round0, root_menus,
                                   visit, x_rows_for_scale)
    from santa.w5r_features import NF, make_scale
    from santa.w5r_policy import Policy
    from santa.w5r_rank import PairSet, fit, load_checkpoint, save_checkpoint
    for k, v in LANE_ENV.items():
        assert os.environ.get(k) == v, f"lane env {k}"
    if a.dry:
        train, code_sha = list(a.dry), "dry"
        assert all(p in DEBUG for p in train), "dry runs may only touch debug parents"
    else:
        m = load_manifest()
        train = m["ids"]["train"]
        code_sha = m["code_sha"]
    cfg_hash = None
    fit_ids, puzzles, inc = load_fit_puzzles()
    (DATA / "witness").mkdir(parents=True, exist_ok=True)
    (DATA / "ckpt").mkdir(parents=True, exist_ok=True)
    env = ProdEnv(puzzles)
    cfg_hash = env.cfg_hash
    store = QStore(DATA / "qcache.jsonl", DATA / "witness")
    store.guard = make_guard("train")
    status = {"stage": a.stage, "partial": False, "blocked": None}
    t0 = self_cpu()
    try:
        menus = root_menus(env, train)
        scale_p = DATA / "scale.json"
        if scale_p.exists():
            scale = np.array([float.fromhex(x) for x in json.load(open(scale_p))["scale_hex"]])
        else:
            scale = make_scale(x_rows_for_scale(env, menus))
            scale_p.write_text(json.dumps({"scale_hex": hexarr(scale), "scale": [float(x) for x in scale]}, indent=1))
        if a.stage == "round0":
            rows = []
            for par in train:
                try:
                    rows.append(round0_visit(env, store, par, scale))
                except BudgetExhausted as e:
                    status["partial"] = True
                    status["blocked"] = f"round 0 stopped at {par}: {e}"
                    break
            with open(DATA / "visits_r0.jsonl", "w") as f:
                for r in rows:
                    f.write(json.dumps(r, sort_keys=True) + "\n")
            if status["partial"]:
                print("PARTIAL round 0:", len(rows), "parents; no gate, no fit")
                return
            tab = []
            better = worse = 0
            valid = True
            for r in rows:
                q = r["queried"]
                b = q[0]
                alts = q[1:]
                if b["status"] != "ok":
                    valid = False
                bl = b["length"]
                imp = any(x["status"] == "ok" and x["length"] < bl for x in alts) if b["status"] == "ok" else False
                wr = any(x["status"] == "ok" and x["length"] > bl for x in alts) if b["status"] == "ok" else False
                better += imp
                worse += wr
                tab.append({"parent": r["parent"], "menu_size": len(r["menu"]), "baseline_len": bl,
                            "alt_lens": [x["length"] for x in alts], "alt_status": [x["status"] for x in alts],
                            "improves": imp, "worse": wr})
            gate = valid and better >= 2 and worse >= 2
            if a.dry:
                gate = valid
            (DATA / "round0_sign_table.json").write_text(json.dumps({"rows": tab, "parents_improving": better, "parents_worse": worse,
                                                                    "baseline_valid_everywhere": valid, "gate_pass": gate}, indent=1))
            print("sign table", json.dumps(tab), "improving", better, "worse", worse, "gate", gate)
            status["gate"] = gate
            if not gate:
                status["blocked"] = "round-0 sign gate failed: published sign table, no fit"
            else:
                pairs = []
                for r in rows:
                    pairs += pairs_from_round0(r)
                ps = PairSet(pairs, allowed_parents=train)
                w, hist = fit(ps)
                ck = save_checkpoint(DATA / "ckpt/w0.json", w, scale, [0], ps.hash(), cfg_hash, hist, code_sha,
                                     {"n_pairs": len(pairs), "arm": "shared"})
                print("w0", ck["checkpoint_hash"], np.round(w, 4).tolist(), "pairs", len(pairs))
        else:
            ck0, w0, sc0 = load_checkpoint(DATA / "ckpt/w0.json")
            assert np.allclose(sc0, scale)
            rows0 = [json.loads(l) for l in open(DATA / "visits_r0.jsonl")]
            pairs0 = [p for r in rows0 for p in pairs_from_round0(r)]
            cur = {"S": (w0, ck0["checkpoint_hash"]), "D": (w0, ck0["checkpoint_hash"])}
            retained_pairs = {"S": [], "D": []}
            for r in (1, 2):
                rows = {"S": [], "D": []}
                done_parents = []
                for par in train:
                    pend = {}
                    try:
                        for arm in ("S", "D"):
                            w, h = cur[arm]
                            pend[arm] = visit(env, store, par, arm, r, Policy(w, scale), h)[0]
                    except BudgetExhausted as e:
                        status["partial"] = True
                        status["blocked"] = f"round {r} stopped at {par}: {e}"
                        break
                    for arm in ("S", "D"):
                        rows[arm] += pend[arm]
                    done_parents.append(par)
                rc = retain(rows["S"], rows["D"])
                for arm in ("S", "D"):
                    with open(DATA / f"visits_r{r}_{arm}.jsonl", "w") as f:
                        for x in rows[arm]:
                            f.write(json.dumps(x, sort_keys=True) + "\n")
                    retained_pairs[arm] += pairs_from_rows(rows[arm])
                print(f"round {r}: parents done {len(done_parents)}", rc)
                status[f"round{r}_parents"] = done_parents
                if status["partial"]:
                    break
                for arm in ("S", "D"):
                    ps = PairSet(pairs0 + retained_pairs[arm], allowed_parents=train)
                    w, hist = fit(ps)
                    ck = save_checkpoint(DATA / f"ckpt/{arm}_w{r}.json", w, scale, list(range(r + 1)), ps.hash(), cfg_hash,
                                         hist, code_sha, {"n_pairs": len(ps.pairs), "arm": arm})
                    cur[arm] = (w, ck["checkpoint_hash"])
                    print(arm, f"w{r}", ck["checkpoint_hash"][:12], np.round(w, 3).tolist(), "pairs", len(ps.pairs))
    except BudgetExhausted as e:
        status["partial"] = True
        status["blocked"] = str(e)
        print("BUDGET", e)
    finally:
        cpu = self_cpu()
        status.update(store_counts=store.counts, cpu=round(cpu, 2), menu_dropped=env.menu_dropped,
                      gen_stats=env.gen.stats)
        (DATA / f"status_{a.stage}.json").write_text(json.dumps(status, indent=1, default=str))
        ledger_add("train", f"collect_{a.stage}", cpu, {"counts": store.counts})
        print("status", json.dumps(status, default=str))


# ----------------------------------------------------------------------------------------------- check
def cmd_check(a):
    from santa import w5_contract as W
    from santa.w5r_collect import ProdEnv, online_run
    from santa.w5r_policy import Policy, Uniform
    from santa.w5r_rank import load_checkpoint
    if a.dry:
        checks = list(a.dry)
        assert all(p in DEBUG for p in checks)
        m = {}
    else:
        m = load_manifest()
        checks = m["ids"]["checks"]
    fit_ids, puzzles, inc = load_fit_puzzles()
    ck = {}
    for name, fn in (("S2", "S_w2"), ("D2", "D_w2")):
        c, w, sc = load_checkpoint(DATA / f"ckpt/{fn}.json")
        ck[name] = (c, Policy(w, sc, name, c["checkpoint_hash"]))
    hashes = {n: v[0]["checkpoint_hash"] for n, v in ck.items()}
    (DATA / "checks_checkpoint_hashes.json").write_text(json.dumps(hashes, indent=1))
    env = ProdEnv(puzzles)
    guard = make_guard("checks")
    results = {"parents": {}, "hashes": hashes}
    status = {"partial": False}
    out = DATA / "checks_results.json"
    if out.exists():
        raise SystemExit("checks already run: one run only")
    try:
        for par in checks:
            res = {}
            guard(15.0)
            B = online_run(env, par, None, ctl_len=inc[par]["len"], cap=15.0, steps=0)
            B["incumbent_len"] = inc[par]["len"]
            B["matches_incumbent"] = B.get("program_sha") == inc[par].get("program_sha")
            res["B"] = B
            ctl = B["length"] if B["length"] is not None else inc[par]["len"]
            arms = [("U0", Uniform(0), 2), ("U1", Uniform(1), 2), ("U2", Uniform(2), 2), ("S2", ck["S2"][1], 2),
                    ("D2", ck["D2"][1], 2), ("D-root", ck["D2"][1], 1)]
            for name, pol, steps in arms:
                guard(10.0)
                if isinstance(pol, Uniform):
                    chooser = lambda s, mn, k, pol=pol: pol.decide(s, mn, k)
                else:
                    chooser = lambda s, mn, k, pol=pol: pol.decide(s, mn)
                res[name] = online_run(env, par, chooser, ctl_len=ctl, cap=10.0, steps=steps)
                print(par, name, res[name]["length"], res[name]["status"], res[name]["cpu"], flush=True)
            results["parents"][par] = res
    except BudgetExhausted as e:
        status["partial"] = True
        status["blocked"] = str(e)
    finally:
        results["status"] = status
        out.write_text(json.dumps(results, indent=1, default=str))
        ledger_add("checks", "check", self_cpu(), {"status": status})
        print("checks CPU", round(self_cpu(), 2), status)


# ----------------------------------------------------------------------------------------------- report
def cmd_report(a):
    sys.path.insert(0, str(ROOT / "scripts"))
    from w5r_report import build        # report builder is not part of the frozen code hashes (reads data only)
    build(DATA, load_manifest(), ROOT)
    ledger_add("report", "report_tables", self_cpu())


def cmd_fixtures(a):
    """Run the R2.1 regression and unit tests (synthetic only); CPU is ledgered under phase fixtures."""
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    rc = subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_w5r_features.py",
                          "tests/test_w5r_rank.py", "tests/test_w5r_collect.py"], cwd=ROOT)
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime) + self_cpu()
    ledger_add("fixtures", "pytest_w5r", cpu, {"rc": rc})
    print(f"fixtures CPU {cpu:.2f}s rc={rc}")
    sys.exit(rc)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("freeze")
    p = sp.add_parser("wrap"); p.add_argument("--phase", required=True); p.add_argument("--label", required=True)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    p = sp.add_parser("profile"); p.add_argument("--parents", nargs="+", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("collect-fit"); p.add_argument("--stage", choices=["round0", "round12"], required=True)
    p.add_argument("--dry", nargs="+"); p.add_argument("--data-dir")
    p = sp.add_parser("check"); p.add_argument("--dry", nargs="+"); p.add_argument("--data-dir")
    sp.add_parser("report")
    sp.add_parser("fixtures")
    a = ap.parse_args()
    global DATA, LEDGER
    if getattr(a, "data_dir", None):
        DATA = Path(a.data_dir)
        LEDGER = DATA / "ledger.jsonl"
    if getattr(a, "dry", None) and not getattr(a, "data_dir", None):
        raise SystemExit("dry runs need --data-dir outside the official folder")
    if a.cmd == "wrap":
        a.cmd = [c for c in a.cmd if c != "--"]
    {"freeze": cmd_freeze, "wrap": cmd_wrap, "profile": cmd_profile, "collect-fit": cmd_collect, "check": cmd_check,
     "report": cmd_report, "fixtures": cmd_fixtures}[a.cmd](a)


if __name__ == "__main__":
    main()
