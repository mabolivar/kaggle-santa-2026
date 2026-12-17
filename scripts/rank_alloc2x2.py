"""S pilot2 driver (stem rank_alloc2x2). Resumable JSONL, one phase per command.

  build  --id X | --all     pre-LNS: 128 pool once per constructor, both policies on it, 96 only when needed
  jobs                      print the frozen LNS job list derived from the build rows (no LNS)
  lns    --id X             run every LNS job of one puzzle under a bench lane (wall-limited!)
  repro                     reproduction checks (A,C vs C's rows; B,D vs R8 dev30.jsonl)
  ledger                    CPU ledger
  report                    tables (verifies every stored program with check_program)

Reserved IDs are never selected; only manifest splits c14 (and dev30_rest23, gated) are loaded.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_alloc2x2 as ra  # noqa: E402
from santa import rank_pipeline as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_baseline import psha  # noqa: E402
from santa.rank_schedule import program_hash  # noqa: E402
from santa.value_lns import warmup  # noqa: E402
from santa.verify import check_program  # noqa: E402

MANIFEST = ROOT / "docs/plans/pilot2_manifest.json"
MAN = json.loads(MANIFEST.read_text())
MHASH = MAN["manifest_hash"]
assert MHASH == "07e4e410adfb6e1c"
SOLVER = MAN["solver_sha"]
OUT = Path(os.environ.get("A2_OUT", ROOT / "submissions/rank_alloc2x2"))      # with programs (gitignored)
DATA = Path(os.environ.get("A2_DATA", ROOT / "docs/plans/rank_alloc2x2-data"))                                   # small copies, no programs
SPLIT = os.environ.get("A2_SPLIT", "c14")
SEEDS = [0, 1]
CELLS = ra.CELLS
CPU_CAP = 2700.0
ORDER = list(MAN["splits"][SPLIT])
assert not set(ORDER) & set(MAN["splits"]["reserved_untouched"])
STRATA = MAN["splits"].get("c14_strata", {})


def jl(path):
    p = Path(path)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def append(path, rec):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")


def charge(phase, pid, cpu, what=""):
    append(OUT / "ledger.jsonl", dict(phase=phase, id=pid, what=what, cpu_s=round(cpu, 3),
                                      core=sorted(os.sched_getaffinity(0)), t=time.time()))


def puzzles(ids):
    want = set(ids)
    return {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv") if p.id in want}


# ----------------------------------------------------------------------------------------------------- build
def cmd_build(a):
    ids = ORDER if a.all else [a.id]
    P = puzzles(ids)
    warm_p = puzzles(["scored_0021"])["scored_0021"]       # cheap, already-exposed c14 puzzle for the untimed numba warm-up
    f = OUT / "builds.jsonl"
    done = {r["id"] for r in jl(f)}
    warmed = False
    for pid in ids:
        assert pid in ORDER and pid not in MAN["splits"]["reserved_untouched"]
        if pid in done:
            continue
        p = P[pid]
        if not warmed:                               # untimed warm-up (numba cache load), charged to the ledger
            for arm in ("anchor", "exact"):
                ra.build_pool(warm_p, arm, 128)
            warmed = True
        c0 = time.process_time()
        rec = dict(id=pid, split=SPLIT, manifest_hash=MHASH, solver_sha=SOLVER, constructors={})
        for arm in ("anchor", "exact"):
            rec["constructors"][arm] = ra.build_constructor(p, arm)
        for cell, (arm, pol) in CELLS.items():
            s = rec["constructors"][arm]["sel"][pol]
            if s["prog"] is not None:
                rec.setdefault("lns_start_cost", {})[cell] = ra.lns_start_cost(p, s["prog"])
        append(f, rec)
        print(pid, f"{time.process_time() - c0:.1f}s", flush=True)
    charge("build", "-", time.process_time(), "whole process: imports, numba load, warm-up, builds, allocation")


def cells_of(rec):
    """Per (puzzle, cell): selected program summary, chosen K, pre-LNS CPU, failure counts."""
    out = {}
    for cell, (arm, pol) in CELLS.items():
        c = rec["constructors"][arm]
        s = c["sel"][pol]
        rows = c["rows"][pol]
        chosen = rows[s["chosen"]] if s["chosen"] else None
        out[cell] = dict(arm=arm, policy=pol, prog=s["prog"], sha=s["sha"], physical=s.get("physical"),
                         chosen=s["chosen"], outcome=s["retry_outcome"], triggered=s["triggered"],
                         cpu_pre=c["cpu_pre"][pol], len128=rows["128"].get("physical"), exact128=rows["128"].get("exact_fit"),
                         sha128=rows["128"].get("sha"), len96=(rows["96"] or {}).get("physical"),
                         failed=sum(1 for r in rows.values() if r and (r.get("failed") or not r.get("ok"))),
                         exact_fit=chosen.get("exact_fit") if chosen else None,
                         rebuilds=chosen.get("rebuilds") if chosen else None, peak=chosen.get("peak") if chosen else None)
    return out


# ------------------------------------------------------------------------------------------------------ jobs
def jobs_for(rec):
    """Frozen job derivation. key = (sha, secs, seed); a job is run once and shared by every cell that maps to it."""
    cs = cells_of(rec)
    maxpre = max(c["cpu_pre"] for c in cs.values())
    jobs = {}
    for cell, c in cs.items():
        if c["prog"] is None:
            continue
        c["equal_secs"] = ra.lns_secs(c["cpu_pre"], maxpre)
        for seed in SEEDS:
            for kind, secs in (("ident", ra.LNS_SECS), ("equal", c["equal_secs"])):
                key = (c["sha"], secs, seed)
                j = jobs.setdefault(key, dict(sha=c["sha"], secs=secs, seed=seed, prog=c["prog"], users=[]))
                j["users"].append((cell, kind))
    return cs, jobs


def key_str(k):
    return f"{k[0][:12]}|{k[1]}|{k[2]}"


def cmd_jobs(a):
    for rec in jl(OUT / "builds.jsonl"):
        cs, jobs = jobs_for(rec)
        print(rec["id"], {c: (v["sha"][:8] if v["sha"] else None, v["physical"], round(v["cpu_pre"], 1), v["equal_secs"]) for c, v in cs.items()},
              len(jobs), "jobs", sum(j["secs"] for j in jobs.values()), "s")


# -------------------------------------------------------------------------------------------------------- lns
def cmd_lns(a):
    recs = {r["id"]: r for r in jl(OUT / "builds.jsonl")}
    rec = recs[a.id]
    assert a.id in ORDER
    P = puzzles([a.id])[a.id]
    cs, jobs = jobs_for(rec)
    f = OUT / "lns.jsonl"
    done = {(r["id"], r["key"]) for r in jl(f)}
    some = next(c["prog"] for c in cs.values() if c["prog"])
    warmup(P, [tuple(i) for i in some])                  # untimed
    todo = []
    for key, j in sorted(jobs.items(), key=lambda kv: (kv[0][2], kv[0][1], kv[0][0])):
        if (a.id, key_str(key)) not in done:
            todo.append((key, j))
    # alternate seed order is irrelevant here (jobs of one seed are consecutive; order within seed sorted by secs/sha)
    for key, j in todo:
        r = rp.run_lns(P, j["prog"], j["sha"], j["secs"], j["seed"])
        r.update(id=a.id, key=key_str(key), sha=j["sha"], secs=j["secs"], seed=j["seed"], users=j["users"],
                 start_len=len(j["prog"]), lns_start_cost=ra.lns_start_cost(P, j["prog"]), manifest_hash=MHASH)
        r["retained"] = len(r["prog"]) if (r["verified"] and len(r["prog"]) <= len(j["prog"])) else len(j["prog"])
        r["raw"] = r.pop("after")
        append(f, r)
        charge("lns-job", a.id, r["cpu"], key_str(key))
        print(a.id, key_str(key), "start", len(j["prog"]), "raw", r["raw"], "cpu", round(r["cpu"], 1), flush=True)
    jobcpu = sum(x["cpu_s"] for x in jl(OUT / "ledger.jsonl") if x["phase"] == "lns-job" and x["id"] == a.id)
    charge("lns-overhead", a.id, max(time.process_time() - jobcpu, 0.0), "whole process minus the per-job charges: imports, numba load, warm-up")


# ------------------------------------------------------------------------------------------------ repro/ledger
def cmd_ledger(a):
    t = {}
    for r in jl(OUT / "ledger.jsonl"):
        t[r["phase"]] = t.get(r["phase"], 0) + r["cpu_s"]
    print(json.dumps({k: round(v, 1) for k, v in t.items()}), "TOTAL", round(sum(t.values()), 1))


def cmd_repro(a):
    crow = jl(ROOT / "docs/plans/rank_pipeline-data/rows_noprog.jsonl")
    r8 = {(r["puzzle"], r["arm"]): r for r in jl(ROOT / "docs/plans/rank_schedule-data/dev30.jsonl")}
    bad = 0
    print("id | cell | check | ours | theirs | ok")
    for rec in jl(OUT / "builds.jsonl"):
        cs = cells_of(rec)
        for cell, c in cs.items():
            arm = c["arm"]
            if c["policy"] == "cur" and SPLIT != "c14":      # no C rows: compare with R8's recorded current allocation
                d = r8[(rec["id"], "anchor128" if arm == "anchor" else "u7_128")]
                for name, ours, th in (("len_cur", c["len128"], d["len_cur"]), ("prog_cur", program_hash([tuple(i) for i in rec["constructors"][arm]["rows"]["cur"]["128"]["prog"]]), d["prog_cur"])):
                    ok = ours == th
                    bad += not ok
                    print(rec["id"][-4:], cell, name, ours, th, "OK" if ok else "MISMATCH")
            elif c["policy"] == "cur":
                b128 = next(r for r in crow if r["id"] == rec["id"] and r["stage"] == "build128" and r["arm"] == arm)
                sel = next(r for r in crow if r["id"] == rec["id"] and r["stage"] == "select" and r["arm"] == arm)
                for name, ours, th in (("sha128", c["sha128"], b128["sha"]), ("len128", c["len128"], b128["physical"]),
                                       ("exact128", c["exact128"], b128["exact_fit"]), ("sel_sha", c["sha"], sel["sha"]),
                                       ("sel_len", c["physical"], sel["physical"]), ("chosen", c["chosen"], sel["chosen"])):
                    ok = ours == th
                    bad += not ok
                    print(rec["id"][-4:], cell, name, ours if name not in ("sha128", "sel_sha") else ours[:10], th if name not in ("sha128", "sel_sha") else th[:10], "OK" if ok else "MISMATCH")
            else:
                d = r8[(rec["id"], "anchor128" if arm == "anchor" else "u7_128")]
                r128 = rec["constructors"][arm]["rows"]["r8"]["128"]
                for name, ours, th in (("len_new", r128["physical"], d["len_new"]), ("prog_new", program_hash([tuple(i) for i in r128["prog"]]), d["prog_new"]),
                                       ("exact_new", r128["exact_fit"], d["exact_new"])):
                    ok = ours == th
                    bad += not ok
                    print(rec["id"][-4:], cell, name, ours, th, "OK" if ok else "MISMATCH")
    print("MISMATCHES", bad)
    return bad


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k != "prog"}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def cmd_export(a):
    DATA.mkdir(parents=True, exist_ok=True)
    for name in ("builds", "lns"):
        rows = jl(OUT / f"{name}.jsonl")
        (DATA / f"{name}_noprog.jsonl").write_text("".join(json.dumps(strip(r), default=str) + "\n" for r in rows))
    (DATA / "ledger.jsonl").write_text((OUT / "ledger.jsonl").read_text())
    print("exported", [p.name for p in DATA.iterdir()])


# ------------------------------------------------------------------------------------------------------ report
def boot(d, n=2000, seed=0):
    rng = random.Random(seed)
    sums = sorted(sum(rng.choice(d) for _ in d) for _ in range(n))
    return sums[int(0.025 * n)], sums[int(0.975 * n)]


def stat(name, d, ids):
    """d: per-puzzle delta (first minus second; negative = first shorter)."""
    if not d:
        return f"| {name} | 0 | - |"
    w, t, l = sum(x < 0 for x in d), sum(x == 0 for x in d), sum(x > 0 for x in d)
    lo, hi = boot(d)
    bw = min(range(len(d)), key=lambda i: d[i])
    bl = max(range(len(d)), key=lambda i: d[i])
    drop = sum(d) - d[bw] if d[bw] < 0 else sum(d)
    return (f"| {name} | {len(d)} | {sum(d):+.1f} | {w}/{t}/{l} | [{lo:+.1f}, {hi:+.1f}] | {drop:+.1f} | "
            f"{ids[bw][-4:]} {d[bw]:+.1f} / {ids[bl][-4:]} {d[bl]:+.1f} |")


HDR = "| comparison | n | sum | W/T/L | 95% CI (puzzle bootstrap) | sum without largest win | largest win / loss |\n|---|---|---|---|---|---|---|"


def table(recs, lns, P):
    """Return dict of per-(id, cell, seed, kind) values; kind in ident, equal."""
    L = {(r["id"], r["key"]): r for r in lns}
    V = {}
    for rec in recs:
        cs, jobs = jobs_for(rec)
        for cell, c in cs.items():
            if c["prog"] is None:
                continue
            for seed in SEEDS:
                for kind, secs in (("ident", ra.LNS_SECS), ("equal", c["equal_secs"])):
                    r = L.get((rec["id"], key_str((c["sha"], secs, seed))))
                    if r:
                        V[(rec["id"], cell, seed, kind)] = r
    return V


def cmd_report(a):
    recs = jl(OUT / "builds.jsonl")
    lns = jl(OUT / "lns.jsonl")
    P = puzzles([r["id"] for r in recs])
    ids = [r["id"] for r in recs]
    C = {r["id"]: cells_of(r) for r in recs}
    V = table(recs, lns, P)
    st = STRATA
    if SPLIT != "c14":        # derived, not selected: stressed = A or C has a non-exact width-128 allocation
        st = dict(stressed=[i for i in ids if C[i]["A"]["exact128"] is not True or C[i]["C"]["exact128"] is not True],
                  both_exact=[i for i in ids if C[i]["A"]["exact128"] is True and C[i]["C"]["exact128"] is True])
    o = []
    # verification
    bad = 0
    for r in lns:
        try:
            check_program(P[r["id"]], [tuple(i) for i in r["prog"]])
            assert psha([tuple(i) for i in r["prog"]]) == r["final_sha"]
        except Exception:  # noqa: BLE001
            bad += 1
    hashfail = sum(1 for r in lns if not r["hash_ok"])
    o.append(f"IDs built: {len(ids)}; LNS rows: {len(lns)}; re-verification failures: {bad}; entering-hash mismatches: {hashfail}; "
             f"LNS errors: {sum(r.get('lns_errors', 0) for r in lns)}; allocation failures (R8 failed flag or not ok): "
             f"{sum(c['failed'] for cs in C.values() for c in cs.values())}\n")
    # pre-LNS
    o.append("## Pre-LNS (per puzzle; len128 = width-128 allocation, sel = selected after conditional 96 retry)\n")
    o.append("| id | stratum | cell | len128 | exact128 | chosen | outcome | sel len | sel sha | rebuilds | peak | pre-LNS CPU | equal-CPU LNS s | LNS start cost |")
    o.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for rec in recs:
        cs, _ = jobs_for(rec)
        for cell in "ABCD":
            c = cs[cell]
            stratum = "stressed" if rec["id"] in st.get("stressed", []) else "both_exact"
            o.append(f"| {rec['id'][-4:]} | {stratum} | {cell} | {c['len128']} | {c['exact128']} | {c['chosen']} | {c['outcome']} | {c['physical']} | "
                     f"{c['sha'][:8]} | {c['rebuilds']} | {c['peak']} | {c['cpu_pre']:.1f} | {c['equal_secs']} | {rec['lns_start_cost'][cell]} |")
    def sums(f):
        return {c: sum(f(C[i][c]) for i in ids) for c in "ABCD"}
    s128, ssel, cpu = sums(lambda c: c["len128"]), sums(lambda c: c["physical"]), sums(lambda c: c["cpu_pre"])
    o.append("\nPre-LNS totals over the puzzles (never summed across constructors): "
             + "; ".join(f"{c}: 128={s128[c]}, selected={ssel[c]}, CPU={cpu[c]:.1f}" for c in "ABCD"))
    o.append("\n" + HDR)
    for name, x, y in (("scheduling alone, width-128, B-A", "B", "A"), ("scheduling alone, width-128, D-C", "D", "C"),
                        ("scheduling alone, width-128, D-B (U7 under R8)", "D", "B")):
        o.append(stat(name, [C[i][x]["len128"] - C[i][y]["len128"] for i in ids], ids))
    for name, x, y in (("after retry, pre-LNS B-A", "B", "A"), ("after retry, pre-LNS D-C", "D", "C"), ("after retry, pre-LNS D-B", "D", "B")):
        o.append(stat(name, [C[i][x]["physical"] - C[i][y]["physical"] for i in ids], ids))
    struct = {k: sum(1 for i in ids if C[i][x]["sha"] == C[i][y]["sha"]) for k, (x, y) in {"B=A": ("B", "A"), "D=C": ("D", "C"), "D=B": ("D", "B")}.items()}
    o.append(f"\nStructural ties (same program hash entering LNS): {struct} of {len(ids)}")
    # LNS
    full = [i for i in ids if all((i, c, s, k) in V for c in "ABCD" for s in SEEDS for k in ("ident", "equal"))]
    o.append(f"\n## After LNS ({len(full)} of {len(ids)} puzzles complete)\n")
    if full:
        def per(i, c, kind, what="retained", seeds=SEEDS):
            return sum(V[(i, c, s, kind)][what] for s in seeds) / len(seeds)
        for kind, label in (("ident", "identical 10 s LNS"), ("equal", "equal end-to-end CPU")):
            o.append(f"### {label}, mean of seeds 0 and 1, retained lengths; puzzles are the unit\n")
            o.append(HDR)
            for what in ("retained", "raw"):
                for name, x, y in (("B-A", "B", "A"), ("D-C", "D", "C"), ("D-B", "D", "B")):
                    for sub, sset in (("all", full), ("stressed", [i for i in full if i in st.get("stressed", [])]),
                                      ("both_exact", [i for i in full if i in st.get("both_exact", [])])):
                        if sub != "all" and what == "raw":
                            continue
                        o.append(stat(f"{name} {what} {sub}", [per(i, x, kind, what) - per(i, y, kind, what) for i in sset], sset))
            for name, x, y in (("B-A", "B", "A"), ("D-C", "D", "C"), ("D-B", "D", "B")):
                for s in SEEDS:
                    o.append(stat(f"{name} retained seed {s} only", [per(i, x, kind, "retained", [s]) - per(i, y, kind, "retained", [s]) for i in full], full))
            o.append("")
        o.append("### Descriptive split of the identical-LNS retained deltas by what A entered LNS with (pre-declared before any LNS)\n")
        o.append(HDR)
        for name, x, y in (("B-A", "B", "A"), ("D-C", "D", "C")):
            same = [i for i in full if C[i][y]["chosen"] == "128" and C[i][x]["sha"] != C[i][y]["sha"]]
            diff = [i for i in full if C[i][y]["chosen"] == "96"]
            tie = [i for i in full if C[i][x]["sha"] == C[i][y]["sha"]]
            for lab, sset in ((f"{name} different program, same 128 DAG (non-exact 128 kept)", same),
                              (f"{name} different DAG (retry 96 chosen by {y})", diff), (f"{name} structural tie", tie)):
                o.append(stat(lab + f" {[i[-4:] for i in sset]}", [per(i, x, "ident") - per(i, y, "ident") for i in sset], sset))
        o.append("")
        o.append("### Per puzzle totals (retained, seed0/seed1), identical LNS | equal CPU\n")
        o.append("| id | A | B | C | D | A eq | B eq | C eq | D eq |\n|---|---|---|---|---|---|---|---|---|")
        for i in full:
            o.append(f"| {i[-4:]} | " + " | ".join(f"{V[(i, c, 0, 'ident')]['retained']}/{V[(i, c, 1, 'ident')]['retained']}" for c in "ABCD") + " | "
                     + " | ".join(f"{V[(i, c, 0, 'equal')]['retained']}/{V[(i, c, 1, 'equal')]['retained']}" for c in "ABCD") + " |")
        # totals
        o.append("\nTotals (retained, mean of seeds): " + "; ".join(f"{c} ident={sum(per(i, c, 'ident') for i in full):.1f} equal={sum(per(i, c, 'equal') for i in full):.1f}" for c in "ABCD"))
        # LNS start behaviour
        rows = [r for r in lns if r["id"] in full]
        nonexact = [r for r in rows if r["lns_start_cost"] < r["start_len"]]
        o.append(f"\nLNS starting cost vs program length: {len(nonexact)} of {len(rows)} LNS runs start from a program with rebuild writes "
                 f"(closure < length); of those, ended below start length: {sum(r['raw'] < r['start_len'] for r in nonexact)}, "
                 f"ended at or below closure: {sum(r['raw'] <= r['lns_start_cost'] for r in nonexact)}, retained start (no gain): "
                 f"{sum(r['raw'] >= r['start_len'] for r in nonexact)}; LNS lost vs start (retained rule used): "
                 f"{sum(r['raw'] > r['start_len'] for r in rows)}")
        # CPU
        o.append("\nMeasured CPU, identical LNS (pre-LNS + 10 s LNS, per cell, summed over puzzles and seed-averaged): "
                 + "; ".join(f"{c}={sum(C[i][c]['cpu_pre'] for i in full) + sum(sum(V[(i, c, s, 'ident')]['cpu'] for s in SEEDS) / 2 for i in full):.1f}" for c in "ABCD"))
        o.append("Measured CPU, equal-CPU runs (pre-LNS + LNS): "
                 + "; ".join(f"{c}={sum(C[i][c]['cpu_pre'] for i in full) + sum(sum(V[(i, c, s, 'equal')]['cpu'] for s in SEEDS) / 2 for i in full):.1f}" for c in "ABCD"))
        # gate
        d = {i: per(i, "B", "ident") - per(i, "A", "ident") for i in full}
        de = {i: per(i, "B", "equal") - per(i, "A", "equal") for i in full}
        dv = list(d.values())
        g1 = (sum(dv) < 0 and sum(x < 0 for x in dv) > sum(x > 0 for x in dv) and (sum(dv) - min(dv)) < 0 and sum(de.values()) <= 0)
        retried = [i for i in full if C[i]["A"]["triggered"]]

        def e2e(i, c, sd):                       # measured end-to-end CPU under identical LNS: pre-LNS + this seed's LNS CPU
            return C[i][c]["cpu_pre"] + V[(i, c, sd, "ident")]["cpu"]
        g2 = bool(retried) and all(e2e(i, "B", s_) < e2e(i, "A", s_) for i in retried for s_ in SEEDS) and all(
            V[(i, "B", s_, "ident")]["retained"] - V[(i, "A", s_, "ident")]["retained"] <= 0 for i in full for s_ in SEEDS)
        o.append(f"\n## Expansion gate (gates.expansion), evaluated on the {len(full)} complete c14 puzzles\n"
                 f"clause 1: sum(B-A ident)={sum(dv):+.1f} <0; wins>losses {sum(x < 0 for x in dv)}>{sum(x > 0 for x in dv)}; "
                 f"sum without largest win {sum(dv) - min(dv):+.1f} <0; equal-CPU B-A sum {sum(de.values()):+.1f} <=0 -> {g1}\n"
                 f"clause 2 (B less measured end-to-end CPU [pre-LNS + identical-LNS CPU, each seed] than A on every retried ID [{len(retried)} IDs: {[i[-4:] for i in retried]}] AND B-A<=0 on every puzzle and seed under identical LNS) -> {g2}\n"
                 f"GATE {'PASSES' if (g1 or g2) else 'FAILS'}")
    print("\n".join(o))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build"); b.add_argument("--id"); b.add_argument("--all", action="store_true")
    sp.add_parser("jobs")
    l = sp.add_parser("lns"); l.add_argument("--id", required=True)
    sp.add_parser("repro"); sp.add_parser("ledger"); sp.add_parser("report"); sp.add_parser("export")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)
