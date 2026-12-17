"""pilot3 N driver (stem pilot3_retry). Resumable JSONL, one phase per command.

  build           pre-LNS for the 14 c14 IDs: anchor 128 pool once; squeeze, R8; 96 only when squeeze is not exact
  plan            frozen job list: cached (pilot2 rows, full key) vs to-measure, estimated CPU, fit against the cap
  lns --max-secs  measure the missing jobs in c14_order, one complete puzzle at a time (run on a bench lane)
  repro           reproduction of pilot2 A / B shas (builds_noprog.jsonl)
  report | export | ledger | charge
Only manifest split c14_order is loaded; reserved and exposed IDs are never touched.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import pilot3_retry as pr  # noqa: E402
from santa import rank_pipeline as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_baseline import psha  # noqa: E402
from santa.verify import check_program  # noqa: E402

MAN = json.loads((ROOT / "docs/plans/pilot3_manifest.json").read_text())
MHASH = MAN["manifest_hash"]
assert MHASH == "39b05cb02807b42c"
ORDER = list(MAN["splits"]["c14_order"])
assert not set(ORDER) & set(MAN["splits"]["reserved_untouched"]) and not set(ORDER) & set(MAN["splits"]["exposed_no_tuning"])
SEEDS = MAN["seeds"]
CAP = float(MAN["workers"]["N"]["cpu_cap_s"])
RESERVE = 120.0           # kept for report, verification, tests, export
OUT = Path(os.environ.get("P3N_OUT", "/home/user/wt3/n_work/out"))
DATA = ROOT / "docs/plans/pilot3_retry-data"
P2DATA = ROOT / "docs/plans/rank_alloc2x2-data"
P2_BASE = "a80daa0"        # solver base of the pilot2 rows (LNS-behaviour modules are byte-identical to HEAD, checked below)
BEHAV = pr.behavior_id(ROOT)
BEHAV_P2 = pr.behavior_id(ROOT, P2_BASE)


def jl(path):
    p = Path(path)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def append(path, rec):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")


def charge(phase, pid, cpu, what="", actual=True):
    append(OUT / "ledger.jsonl", dict(phase=phase, id=pid, what=what, cpu_s=round(cpu, 3), core=sorted(os.sched_getaffinity(0)), t=time.time()))


def spent():
    return sum(r["cpu_s"] for r in jl(OUT / "ledger.jsonl"))


def puzzles(ids):
    want = set(ids)
    return {p.id: p for p in load_puzzles(ROOT / "data/puzzles.csv") if p.id in want}


def p2_cache():
    """Stored pilot2 LNS rows, keyed with the full reuse key. Valid only if the LNS-behaviour sources are identical."""
    if BEHAV != BEHAV_P2:
        return {}
    return {pr.row_key(r, BEHAV_P2): r for r in jl(P2DATA / "lns_noprog.jsonl") if pr.reusable(r)}


def own_rows():
    return {pr.row_key(r, BEHAV): r for r in jl(OUT / "lns.jsonl") if pr.reusable(r)}


def cache_all():
    c = dict(p2_cache())
    c.update(own_rows())
    return c


# ----------------------------------------------------------------------------------------------------- build
def cmd_build(a):
    P = puzzles(ORDER)
    f = OUT / "builds.jsonl"
    done = {r["id"] for r in jl(f)}
    warm = P["scored_0021"]
    pr.build_pool(warm, "anchor", 128)           # untimed warm-up on the cheap puzzle only
    for pid in ORDER:
        if pid in done:
            continue
        c0 = time.process_time()
        rec = pr.build_arms(P[pid])
        rec.update(id=pid, manifest_hash=MHASH, behavior=BEHAV,
                   dag={x: pr.dag_hash(P[pid], r["prog"]) for x, r in rec["arms"].items() if r["prog"]})
        append(f, rec)
        print(pid, f"{time.process_time() - c0:.1f}s", {x: (r["physical"], round(r["pre"], 1)) for x, r in rec["arms"].items()}, flush=True)
    charge("build", "-", time.process_time(), "whole process: imports, numba load, warm-up, builds, allocation, verification")


def builds():
    return {r["id"]: r for r in jl(OUT / "builds.jsonl")}


# ------------------------------------------------------------------------------------------------- plan
def plan_rows():
    cache, B = cache_all(), builds()
    out = []
    for pid in ORDER:
        if pid not in B:
            continue
        d = pr.derive_jobs(B[pid]["arms"], SEEDS)
        cached, todo = pr.split_jobs(pid, d["jobs"], cache, BEHAV)
        out.append((pid, d, cached, todo))
    return out


def cmd_plan(a):
    tot_fresh = tot_cached = 0.0
    for pid, d, cached, todo in plan_rows():
        fresh = sum(j["secs"] for _, j, _ in todo)
        tot_fresh += fresh
        tot_cached += sum(j["secs"] for _, j, _ in cached)
        print(pid[-4:], "equal_secs", d["equal_secs"], "jobs", len(d["jobs"]), "cached", len(cached), "to-measure", len(todo), f"fresh {fresh:.1f}s")
    est = tot_fresh + 15 * len(plan_rows())
    print(f"to-measure LNS seconds {tot_fresh:.1f}; est with per-puzzle overhead {est:.1f}; spent {spent():.1f}; cap {CAP}; "
          f"fits={spent() + est + RESERVE <= CAP}")


# --------------------------------------------------------------------------------------------------- lns
def cmd_lns(a):
    P = puzzles(ORDER)
    B = builds()
    t_start = time.time()
    warmed = False
    for pid, d, cached, todo in plan_rows():
        if not todo:
            continue
        fresh = sum(j["secs"] for _, j, _ in todo)
        if spent() + fresh + 20 + RESERVE > CAP:
            print("STOP: puzzle", pid, "would exceed the cap; incomplete coverage from here", flush=True)
            return
        if time.time() - t_start + fresh + 20 > a.max_secs:
            print("chunk time used; rerun", flush=True)
            return
        c0 = time.process_time()
        if not warmed:
            w = P["scored_0021"]
            warmup_prog = pr.build_arms(w)["arms"]["A"]["prog"]       # cheap puzzle only
            from santa.value_lns import warmup
            warmup(w, [tuple(i) for i in warmup_prog])
            warmed = True
        jobcpu = 0.0
        for key, j, _ in sorted(todo, key=lambda kj: (kj[0][2], kj[0][1], kj[0][0])):
            r = rp.run_lns(P[pid], j["prog"], j["sha"], j["secs"], j["seed"])
            r.update(id=pid, key=f"{j['sha'][:12]}|{j['secs']}|{j['seed']}", sha=j["sha"], secs=j["secs"], seed=j["seed"], users=j["users"],
                     start_len=len(j["prog"]), manifest_hash=MHASH, behavior=BEHAV, config="improve(time_limit,seed)")
            r["retained"] = len(r["prog"]) if (r["verified"] and len(r["prog"]) <= len(j["prog"])) else len(j["prog"])
            r["raw"] = r.pop("after")
            append(OUT / "lns.jsonl", r)
            charge("lns-job", pid, r["cpu"], r["key"])
            jobcpu += r["cpu"]
            print(pid, r["key"], "start", len(j["prog"]), "raw", r["raw"], "retained", r["retained"], "cpu", round(r["cpu"], 1), flush=True)
        charge("lns-overhead", pid, max(time.process_time() - c0 - jobcpu, 0.0), "numba warm-up, process work outside jobs")
    print("all planned jobs measured")


# --------------------------------------------------------------------------------------------- repro etc
def cmd_repro(a):
    b2 = {r["id"]: r for r in jl(P2DATA / "builds_noprog.jsonl")}
    B = builds()
    bad = n = 0
    for pid in ORDER:
        if pid not in B:
            continue
        a2 = b2[pid]["constructors"]["anchor"]
        ar = B[pid]["arms"]
        checks = [("A sel sha vs pilot2 A", ar["A"]["sha"], a2["sel"]["cur"]["sha"]), ("A chosen", ar["A"]["chosen"], a2["sel"]["cur"]["chosen"]),
                  ("N sha vs pilot2 squeeze128", ar["N"]["sha"], a2["rows"]["cur"]["128"]["sha"]),
                  ("R sha vs pilot2 R8 128 (B)", ar["R"]["sha"], a2["rows"]["r8"]["128"]["sha"])]
        for name, x, y in checks:
            n += 1
            ok = x == y
            bad += not ok
            print(pid[-4:], name, "OK" if ok else f"MISMATCH {str(x)[:10]} vs {str(y)[:10]}")
    print("checks", n, "mismatches", bad)


def cmd_ledger(a):
    t = {}
    for r in jl(OUT / "ledger.jsonl"):
        t[r["phase"]] = t.get(r["phase"], 0) + r["cpu_s"]
    print(json.dumps({k: round(v, 1) for k, v in t.items()}), "TOTAL", round(sum(t.values()), 1), "cap", CAP)


def cmd_charge(a):
    charge(a.phase, "-", a.cpu, a.what)


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k != "prog"}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def cmd_export(a):
    DATA.mkdir(parents=True, exist_ok=True)
    for name in ("builds", "lns"):
        (DATA / f"{name}_noprog.jsonl").write_text("".join(json.dumps(strip(r), default=str) + "\n" for r in jl(OUT / f"{name}.jsonl")))
    (DATA / "ledger.jsonl").write_text((OUT / "ledger.jsonl").read_text())


# ------------------------------------------------------------------------------------------------- report
def cmd_report(a):
    B = builds()
    P = puzzles(ORDER)
    p2 = p2_cache()
    own = own_rows()
    o = []
    V = {}      # (pid, arm, kind, seed) -> (row, src)
    for pid in ORDER:
        if pid not in B:
            continue
        arms = B[pid]["arms"]
        d = pr.derive_jobs(arms, SEEDS)
        for arm, r in arms.items():
            if r["prog"] is None:
                continue
            for kind in ("ident", "equal"):
                secs = 10.0 if kind == "ident" else d["equal_secs"][arm]
                for sd in SEEDS:
                    k = pr.cache_key(pid, r["sha"], secs, sd, BEHAV)
                    if k in own:
                        V[(pid, arm, kind, sd)] = (own[k], "measured")
                    elif k in p2:
                        V[(pid, arm, kind, sd)] = (p2[k], "cached-pilot2")
    # verification of measured rows
    bad = 0
    for r in jl(OUT / "lns.jsonl"):
        try:
            check_program(P[r["id"]], [tuple(i) for i in r["prog"]])
            assert psha([tuple(i) for i in r["prog"]]) == r["final_sha"]
        except Exception:  # noqa: BLE001
            bad += 1
    for pid in ORDER:
        if pid in B:
            for arm, r in B[pid]["arms"].items():
                if r["prog"]:
                    check_program(P[pid], [tuple(i) for i in r["prog"]])
    o.append(f"manifest {MHASH}; LNS behaviour id now {BEHAV}, pilot2 base {BEHAV_P2} (cache {'enabled' if BEHAV == BEHAV_P2 else 'DISABLED'})")
    o.append(f"IDs built {len(B)}/{len(ORDER)}; measured rows {len(jl(OUT / 'lns.jsonl'))}; re-verification failures {bad}; "
             f"hash mismatches {sum(1 for r in jl(OUT / 'lns.jsonl') if not r['hash_ok'])}; entering programs verified (all arms)\n")
    o.append("## Pre-LNS rows (c14_order)\n")
    o.append("| id | arm | len | exact | chosen | retry | triggered | closure | rebuilds | start cost | pre-LNS CPU | equal-CPU LNS s | sha | DAG |")
    o.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for pid in ORDER:
        if pid not in B:
            continue
        d = pr.derive_jobs(B[pid]["arms"], SEEDS)
        for arm, r in B[pid]["arms"].items():
            o.append(f"| {pid[-4:]} | {arm} | {r['physical']} | {r.get('exact')} | {r['chosen']} | {r['retry']} | {r['triggered']} | {r.get('closure')} | "
                     f"{r.get('rebuilds')} | {r['start_cost']} | {r['pre']:.1f} | {d['equal_secs'].get(arm)} | {r['sha'][:8]} | {B[pid]['dag'].get(arm)} |")
    ids_done = [pid for pid in ORDER if pid in B and all((pid, a_, k, s) in V for a_ in pr.ARMS for k in ("ident", "equal") for s in SEEDS if B[pid]["arms"][a_]["prog"])]
    o.append(f"\nPuzzles with all LNS rows (cached or measured): {len(ids_done)} of {len(ORDER)}: {[i[-4:] for i in ids_done]}")
    missing = [pid[-4:] for pid in ORDER if pid not in ids_done]
    o.append(f"Incomplete / not run: {missing}\n")
    HDR = "| contrast | n | sum | W/T/L | 95% CI | sum w/o largest win | largest win / loss |\n|---|---|---|---|---|---|---|"

    def per(pid, arm, kind, what="retained", seeds=SEEDS):
        return sum(V[(pid, arm, kind, s)][0][what] for s in seeds) / len(seeds)

    def line(name, d, ids):
        s = pr.summarize(d, ids)
        if not s["n"]:
            return f"| {name} | 0 |"
        return (f"| {name} | {s['n']} | {s['sum']:+.1f} | {s['W']}/{s['T']}/{s['L']} | [{s['lo']:+.1f}, {s['hi']:+.1f}] | {s['drop_largest_win']:+.1f} | "
                f"{s['best'][0][-4:]} {s['best'][1]:+.1f} / {s['worst'][0][-4:]} {s['worst'][1]:+.1f} |")

    S = {}
    for kind, label in (("ident", "primary: identical 10 s LNS"), ("equal", "secondary: matched total CPU")):
        o.append(f"## {label} (retained length, mean of seeds 0 and 1, puzzles are the unit; first minus second, negative = first shorter)\n")
        o.append(HDR)
        for x, y in pr.CONTRASTS:
            d = [per(i, x, kind) - per(i, y, kind) for i in ids_done]
            S[(kind, x, y)] = pr.summarize(d, ids_done)
            o.append(line(f"{x}-{y}", d, ids_done))
            for sd in SEEDS:
                o.append(line(f"{x}-{y} seed {sd} only", [per(i, x, kind, "retained", [sd]) - per(i, y, kind, "retained", [sd]) for i in ids_done], ids_done))
            o.append(line(f"{x}-{y} raw", [per(i, x, kind, "raw") - per(i, y, kind, "raw") for i in ids_done], ids_done))
        o.append("")
    # classification
    o.append("## Input class per contrast (unchanged = same program hash, reordering = same DAG different program, replacement = different DAG)\n")
    o.append(HDR)
    for kind in ("ident", "equal"):
        for x, y in pr.CONTRASTS:
            cls = {}
            for i in ids_done:
                ax, ay = B[i]["arms"][x], B[i]["arms"][y]
                cls.setdefault(pr.input_class(ax["sha"], ay["sha"], B[i]["dag"][x], B[i]["dag"][y]), []).append(i)
            for c, sset in sorted(cls.items()):
                o.append(line(f"{kind} {x}-{y} {c} {[i[-4:] for i in sset]}", [per(i, x, kind) - per(i, y, kind) for i in sset], sset))
    o.append("\n## Per-puzzle LNS rows (retained, seed0/seed1; src c=cached pilot2, m=measured)\n")
    o.append("| id | kind | A | N | R | A src | N src | R src |\n|---|---|---|---|---|---|---|---|")
    for i in ids_done:
        for kind in ("ident", "equal"):
            o.append(f"| {i[-4:]} | {kind} | " + " | ".join(f"{V[(i, ar, kind, 0)][0]['retained']}/{V[(i, ar, kind, 1)][0]['retained']}" for ar in pr.ARMS) + " | "
                     + " | ".join("".join("c" if V[(i, ar, kind, s)][1] == "cached-pilot2" else "m" for s in SEEDS) for ar in pr.ARMS) + " |")
    # CPU
    def logical(arm, kind):
        return sum(B[i]["arms"][arm]["pre"] + sum(V[(i, arm, kind, s)][0]["cpu"] for s in SEEDS) / 2 for i in ids_done)
    o.append("\nLogical CPU per arm (pre-LNS + LNS, cached rows charged at their original CPU; summed over puzzles, seed-averaged): "
             + "; ".join(f"{ar} ident {logical(ar, 'ident'):.1f} equal {logical(ar, 'equal'):.1f}" for ar in pr.ARMS))
    o.append("Pre-LNS CPU summed (all built IDs): " + "; ".join(f"{ar} {sum(B[i]['arms'][ar]['pre'] for i in B):.1f}" for ar in pr.ARMS))
    nc = sum(1 for v in V.values() if v[1] == "cached-pilot2")
    o.append(f"LNS rows: {nc} cached-pilot2, {len(V) - nc} measured (this study)")
    # invalid
    inv = {ar: sum(1 for i in B if B[i]["arms"][ar]["failed"] or not B[i]["arms"][ar]["alloc_ok"]) + sum(1 for k, v in V.items() if k[1] == ar and not v[0]["verified"]) for ar in pr.ARMS}
    o.append(f"Invalid/failed rows per arm (failed allocation or unverified LNS output): {inv}")
    if ids_done and ("equal", "R", "N") in S:
        ad = pr.advance(S[("equal", "R", "N")], inv["R"])
        o.append(f"\n## Advance rule (plan, literal): {ad}")
        o.append(f"N vs R at matched CPU: R-N sum {S[('equal', 'R', 'N')]['sum']:+.1f}; N-A identical {S[('ident', 'N', 'A')]['sum']:+.1f}, equal {S[('equal', 'N', 'A')]['sum']:+.1f}")
    print("\n".join(o))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("build"); sp.add_parser("plan"); l = sp.add_parser("lns"); l.add_argument("--max-secs", type=float, default=780)
    sp.add_parser("repro"); sp.add_parser("ledger"); sp.add_parser("report"); sp.add_parser("export")
    c = sp.add_parser("charge"); c.add_argument("phase"); c.add_argument("cpu", type=float); c.add_argument("what", default="")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)
