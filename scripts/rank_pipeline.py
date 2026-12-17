"""C pilot driver (resumable JSONL). One ID at a time:
  run --id scored_0751 [--out submissions/rank_pipeline/rows.jsonl]
      build both arms (128, conditional 96), then per seed (0, 1): identical 10 s LNS on both arms, then the matched
      total-CPU LNS for the cheaper-construction arm. Wall-limited: run only under a bench lane lock.
  ledger   sum of recorded CPU
  report   tables (verifies every stored program with check_program)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from santa import rank_pipeline as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_baseline import psha, replay_ok  # noqa: E402
from santa.value_lns import warmup
from santa.verify import check_program  # noqa: E402

OUT = "submissions/rank_pipeline/rows.jsonl"
MANIFEST = "docs/plans/pilot_manifest.json"
ORDER = ["scored_0751", "scored_0938", "scored_0357", "scored_0021", "scored_0968", "scored_0864", "scored_0494",
         "scored_0996", "scored_0447", "scored_0275", "scored_0759", "scored_0492", "scored_0516", "scored_0947"]
ARMS = ["anchor", "exact"]
SEEDS = [0, 1]
MHASH = "a7aa78d8eb7b4b19"
SOLVER = "2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e"


def load(out):
    p = Path(out)
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def cmd_run(a):
    man = json.load(open(MANIFEST))
    assert a.id in man["splits"]["dev30_diagnostic"] and a.id not in man["splits"]["reserved_untouched"], a.id
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    p = P[a.id]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    rows = load(a.out)
    if any(r["id"] == a.id and r["stage"] == "done" for r in rows):
        print("already done", a.id); return
    cw0 = time.process_time()
    f = open(a.out, "a")

    def emit(r):
        f.write(json.dumps(dict(r, id=a.id, split="dev30_diagnostic", manifest_hash=MHASH, solver_sha=SOLVER), default=str) + "\n"); f.flush()
    built = {}
    for arm in ARMS:                                   # interleaved by arm, deterministic construction
        b = rp.build_arm(p, arm)
        built[arm] = b
        for K, r in (("128", b["r128"]), ("96", b["r96"])):
            if r is None:
                continue
            emit(dict(stage=f"build{K}", arm=arm, ok=r.get("ok"), virtual=r.get("virtual"), physical=r.get("physical"),
                      exact_fit=r.get("exact_fit"), sha=r.get("sha"), cpu=r["cpu"], cpu_build=r.get("cpu_build"),
                      cpu_squeeze=r.get("cpu_squeeze"), wall=r["wall"], err=r.get("err"),
                      prog=r.get("prog")))
        s = b["sel"]
        emit(dict(stage="select", arm=arm, triggered=s["triggered"], chosen=s["chosen"], outcome=s["retry_outcome"],
                  physical=s.get("physical"), sha=s["sha"], cpu_construct=b["cpu_construct"],
                  wall_construct=b["wall_construct"], prog=s["prog"], fallback=s["prog"] is None))
    if any(built[x]["sel"]["prog"] is None for x in ARMS):
        emit(dict(stage="done", cpu_process=time.process_time(), failure="no valid program for an arm; LNS skipped")); return
    warmup(p, [tuple(i) for i in built["anchor"]["sel"]["prog"]])
    cons = {x: built[x]["cpu_construct"] for x in ARMS}
    cheap = min(ARMS, key=lambda x: cons[x])
    for seed in SEEDS:
        for arm in (ARMS if seed % 2 == 0 else ARMS[::-1]):          # alternate order across seeds
            s = built[arm]["sel"]
            r = rp.run_lns(p, s["prog"], s["sha"], a.lns_secs, seed)
            emit(dict(stage="lns10", arm=arm, seed=seed, cpu_construct=cons[arm], **r))
        other = [x for x in ARMS if x != cheap][0]
        secs = rp.matched_secs(cons[cheap], cons[other], base=a.lns_secs)
        if secs > a.lns_secs + 1e-9:
            s = built[cheap]["sel"]
            r = rp.run_lns(p, s["prog"], s["sha"], secs, seed)
            emit(dict(stage="lnsmatch", arm=cheap, seed=seed, secs=secs, cpu_construct=cons[cheap], **r))
    bad = [r for r in load(a.out) if r["id"] == a.id and r["stage"].startswith("lns") and not (r["hash_ok"] and r["verified"])]
    emit(dict(stage="done", cpu_process=time.process_time(), cpu_driver=time.process_time() - cw0, hash_or_verify_failures=len(bad)))
    f.close()


def cmd_ledger(a):
    tot = 0.0
    for r in load(a.out):
        if r["stage"] == "done":
            tot += r.get("cpu_process", 0.0)       # whole process: imports, numba load, warmup, builds, LNS
    print(f"{tot:.1f}")


U7ROWS = "docs/plans/pulse_sbalt-data/rows_noprog.jsonl"
STRESS = {"scored_0751", "scored_0357", "scored_0494", "scored_0968", "scored_0447", "scored_0759"}


def boot(d, n=2000, seed=0):
    rng = random.Random(seed)
    sums = sorted(sum(rng.choice(d) for _ in d) for _ in range(n))
    return sums[int(0.025 * n)], sums[int(0.975 * n)]


def wtl_line(name, d, ids, cpu_delta=None):
    """d: per-puzzle (U7 - anchor) length delta (negative = U7 shorter)."""
    w = sum(x < 0 for x in d); t = sum(x == 0 for x in d); l = sum(x > 0 for x in d)
    lo, hi = boot(d)
    bw = min(range(len(d)), key=lambda i: d[i]); bl = max(range(len(d)), key=lambda i: d[i])
    drop = sum(d) - d[bw] if d[bw] < 0 else sum(d)
    return (f"| {name} | {len(d)} | {sum(d):+.1f} | {w}/{t}/{l} | [{lo:+.1f}, {hi:+.1f}] | {drop:+.1f} | "
            f"{ids[bw][-4:]} {d[bw]:+.1f} / {ids[bl][-4:]} {d[bl]:+.1f} |")


def cmd_report(a):
    P = {p.id: p for p in load_puzzles("data/puzzles.csv")}
    rows = load(a.out)
    done = [r["id"] for r in rows if r["stage"] == "done" and not r.get("failure")]
    ids = [i for i in ORDER if i in done]
    fails = [r for r in rows if r["stage"] == "done" and r.get("failure")]
    G = {}
    for r in rows:
        if r["id"] in ids:
            G.setdefault((r["id"], r["stage"], r["arm"] if "arm" in r else None, r.get("seed")), r)
    bad = []
    for r in rows:
        if r.get("prog") and r["stage"] in ("select", "lns10", "lnsmatch", "build128", "build96"):
            try:
                p = [tuple(i) for i in r["prog"]]
                n = check_program(P[r["id"]], p)
                assert psha(p) == (r["sha"] if "sha" in r and r["stage"] in ("select", "build128", "build96") else r["final_sha"])
            except Exception as e:  # noqa: BLE001
                bad.append((r["id"], r["stage"], r.get("arm"), repr(e)[:60]))
    hashfail = sum(1 for r in rows if r["stage"].startswith("lns") and not r["hash_ok"])
    print(f"IDs completed: {len(ids)} {ids}\nIncomplete/failed IDs: {fails}\nre-verification failures: {bad}; "
          f"hash-entering-LNS mismatches: {hashfail}\n")

    def g(i, st, arm, seed=None):
        return G.get((i, st, arm, seed))
    stage = {}          # (arm, name) -> {id: value}
    cons = {}
    for arm in ARMS:
        stage[(arm, "128")] = {i: g(i, "build128", arm)["physical"] for i in ids}
        stage[(arm, "sel")] = {i: g(i, "select", arm)["physical"] for i in ids}
        cons[arm] = {i: g(i, "select", arm)["cpu_construct"] for i in ids}
        for sd in SEEDS:
            stage[(arm, f"lns10s{sd}")] = {i: g(i, "lns10", arm, sd)["after"] for i in ids}
            stage[(arm, f"matchs{sd}")] = {i: (g(i, "lnsmatch", arm, sd) or g(i, "lns10", arm, sd))["after"] for i in ids}
    def mean(arm, nm):
        return {i: sum(stage[(arm, f"{nm}s{sd}")][i] for sd in SEEDS) / len(SEEDS) for i in ids}
    stage[("anchor", "lns10")] = mean("anchor", "lns10"); stage[("exact", "lns10")] = mean("exact", "lns10")
    stage[("anchor", "match")] = mean("anchor", "match"); stage[("exact", "match")] = mean("exact", "match")

    def table(title, sel_ids, extra=""):
        print(f"### {title}\n| comparison (U7 - anchor, physical) | n | delta sum | W/T/L | 95% CI (puzzles) | drop largest win | largest win / loss |\n|---|---|---|---|---|---|---|")
        for nm, lab in (("128", "before retry (pool 128)"), ("sel", "after conditional retry"),
                        ("lns10s0", "after retry + 10 s LNS, seed 0"), ("lns10s1", "after retry + 10 s LNS, seed 1"),
                        ("lns10", "after retry + 10 s LNS, mean of seeds (identical LNS)"),
                        ("matchs0", "equal total CPU, seed 0"), ("matchs1", "equal total CPU, seed 1"),
                        ("match", "equal total CPU, mean of seeds")):
            d = [stage[("exact", nm)][i] - stage[("anchor", nm)][i] for i in sel_ids]
            if d:
                print(wtl_line(lab, d, sel_ids))
        print()
    table("All completed IDs", ids)
    table("Allocation-stressed stratum", [i for i in ids if i in STRESS])
    table("Both-exact stratum", [i for i in ids if i not in STRESS])
    print("### Totals (sum over completed IDs; LNS columns are means over the two seeds)")
    print("| arm | pool128 phys | after retry | after 10 s LNS | equal-cost LNS | construct CPU | LNS CPU (10 s runs, both seeds) | extra matched LNS CPU | triggered | retry better/tie/worse/failed |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for arm in ARMS:
        lc = sum(g(i, "lns10", arm, sd)["cpu"] for i in ids for sd in SEEDS)
        mc = sum(g(i, "lnsmatch", arm, sd)["cpu"] for i in ids for sd in SEEDS if g(i, "lnsmatch", arm, sd))
        oc = [g(i, "select", arm)["outcome"] for i in ids]
        print(f"| {arm} | {sum(stage[(arm,'128')].values())} | {sum(stage[(arm,'sel')].values())} | "
              f"{sum(stage[(arm,'lns10')].values()):.1f} | {sum(stage[(arm,'match')].values()):.1f} | "
              f"{sum(cons[arm].values()):.1f} | {lc:.1f} | {mc:.1f} | {sum(g(i,'select',arm)['triggered'] for i in ids)} | "
              f"{oc.count('retry-better')}/{oc.count('retry-tie')}/{oc.count('retry-worse')}/{oc.count('retry-failed')+oc.count('no-valid-program')} |")
    wall = {arm: sum(g(i, 'select', arm)['wall_construct'] for i in ids) for arm in ARMS}
    print(f"\nConstruction wall s: {wall}. LNS wall s (identical, both seeds): "
          f"{ {arm: round(sum(g(i,'lns10',arm,sd)['wall'] for i in ids for sd in SEEDS),1) for arm in ARMS} }")
    print("\n### Per ID (physical): 128 / after retry [outcome] / LNS10 seed0,seed1 / equal-cost seed0,seed1 ; construct CPU")
    print("| id | arm | 128 (exact) | retry | selected | LNS10 s0,s1 | equal-cost s0,s1 | construct CPU s |\n|---|---|---|---|---|---|---|---|")
    for i in ids:
        for arm in ARMS:
            b = g(i, "build128", arm); s = g(i, "select", arm)
            print(f"| {i} | {arm} | {b['physical']} ({b['exact_fit']}) | {s['outcome']} | {s['physical']} [{s['chosen']}] | "
                  f"{stage[(arm,'lns10s0')][i]},{stage[(arm,'lns10s1')][i]} | {stage[(arm,'matchs0')][i]},{stage[(arm,'matchs1')][i]} | {s['cpu_construct']:.1f} |")
    # reference check vs U7 rows (independent earlier run on the U7 base)
    u7 = {}
    for l in open(U7ROWS):
        r = json.loads(l); u7[(r["id"], r["arm"])] = r
    print("\n### Reference check against the earlier U7 rows (sha / length)")
    mism = []
    for i in ids:
        for arm, ua in (("anchor", "control"), ("exact", "alt-exact-K8")):
            b = g(i, "build128", arm); u = u7[(i, ua)]
            if b["sha"] != u["sha"]:
                mism.append((i, arm, "128", b["physical"], u["len"]))
            if g(i, "build96", arm) and arm == "exact":
                u9 = u7.get((i, "alt-exact-K8-p96"))
                if u9 and g(i, "build96", arm)["sha"] != u9.get("sha"):
                    mism.append((i, arm, "96", g(i, "build96", arm)["physical"], u9.get("len")))
    print(f"mismatching builds: {mism}")


M12_IDS = ["scored_0618", "scored_0930", "scored_0578", "scored_0136", "scored_0134", "scored_0461"]
V18 = "/home/user/kaggle-santa-2026/submissions/v18.csv"
V18_SHA = "9df5e8b6bf6fa03e4180f39024b7cff5b03306ffc19f8d83a31ec3324720a799"


def cmd_m12(a):
    """Secondary screen: construct_la K=128 (+ squeeze, check) then 10 s LNS (seed 0) vs the verified v18 incumbent
    given LNS for the same total CPU (construction CPU + 10 s), seeds 0 and 1. Read-only v18; no retry on either side."""
    from santa.io import load_submission
    from santa.pulse_sbalt import program_of
    from santa.split_beam_la import construct_la
    from santa.rank_baseline import file_sha
    from santa.value_lns import improve
    assert file_sha(V18) == V18_SHA, "v18 hash mismatch"
    man = json.load(open(MANIFEST))
    assert a.id in man["splits"]["dev30_diagnostic"] and a.id not in man["splits"]["reserved_untouched"]
    p = {q.id: q for q in load_puzzles("data/puzzles.csv")}[a.id]
    inc = [tuple(i) for i in load_submission(V18)[a.id]]
    n_inc = check_program(p, inc)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    c0, w0 = time.process_time(), time.time()
    warmup(p, inc)
    row = dict(id=a.id, stage="m12", split="dev30_diagnostic", manifest_hash=MHASH, solver_sha=SOLVER, incumbent=n_inc,
               incumbent_sha=psha(inc), cpu_warm=time.process_time() - c0)
    c1, w1 = time.process_time(), time.time()
    try:
        pool = construct_la(p, 128)
        prog, info = program_of(p, pool)
    except Exception as e:  # noqa: BLE001
        prog, info = None, {"err": repr(e)[:150]}
    cb = time.process_time() - c1
    row.update(la_cpu_build=cb, la_wall_build=time.time() - w1, la_exact=info.get("exact_fit"))
    if prog is None:
        row.update(la_failure=info)
    else:
        row.update(la_virtual=len(pool.defs), la_physical=len(prog), la_sha=psha(prog))
        r = rp.run_lns(p, prog, psha(prog), a.lns_secs, 0)
        row.update(la_lns_after=r["after"], la_lns_cpu=r["cpu"], la_lns_wall=r["wall"], la_hash_ok=r["hash_ok"],
                   la_verified=r["verified"])
    T = a.lns_secs + cb
    row["T_incumbent"] = T
    row["inc"] = []
    for seed in SEEDS:
        r = rp.run_lns(p, inc, psha(inc), T, seed)
        row["inc"].append(dict(seed=seed, after=r["after"], cpu=r["cpu"], wall=r["wall"], verified=r["verified"],
                               hash_ok=r["hash_ok"]))
    row["cpu_process"] = time.process_time()
    Path(a.out).open("a").write(json.dumps(row) + "\n")
    print(json.dumps({k: v for k, v in row.items() if k != "inc"}), row["inc"])


def main():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--id", required=True); r.add_argument("--out", default=OUT)
    r.add_argument("--lns-secs", type=float, default=rp.LNS_SECS)
    l = sp.add_parser("ledger"); l.add_argument("--out", default=OUT)
    rp_ = sp.add_parser("report"); rp_.add_argument("--out", default=OUT)
    mm = sp.add_parser("m12"); mm.add_argument("--id", required=True); mm.add_argument("--out", default="submissions/rank_pipeline/m12.jsonl")
    mm.add_argument("--lns-secs", type=float, default=rp.LNS_SECS)
    a = ap.parse_args()
    {"run": cmd_run, "ledger": cmd_ledger, "report": cmd_report, "m12": cmd_m12}[a.cmd](a)


if __name__ == "__main__":
    main()
