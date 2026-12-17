"""R5 allocation teacher (rank_physical): physical consequences of construction decisions on the pilot.

Subcommands (all resumable; append JSONL under submissions/rank_physical/; CPU = process time, charged to a ledger):

  smoke                     deterministic seconds-long check on one tiny puzzle (no ledger)
  fixed  [--ids a,b]        step 1, fixed DAG: anchor K=128 (+ snapshots at the manifest's sampled decisions,
                            hashes checked against r0_states.jsonl), U7-exact K=128, anchor K=96; squeeze reports
  forks  [--ids a,b]        step 2: candidate actions at each snapshot (anchor, U7-exact, alt1, alt2, deduplicated),
                            non-anchor ones completed with the anchor continuation (nalt=1), squeezed, checked;
                            schema rows -> rows.jsonl
  u96    [--ids a,b]        U7-exact at K=96 (needed for the `both` control on the U7 arm)
  stress                    frozen stress screen over train_pool (non-pilot): anchor K=128 squeeze, see doc
  report                    markdown tables to stdout; --publish copies rows to the exchange (+ .sha256)

Every timed command:  OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src \
    flock /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_physical.py <cmd> ...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import rank_manifest as rm  # noqa: E402
from santa import rank_physical as rp  # noqa: E402
from santa.io import load_puzzles  # noqa: E402

OUT = Path(os.environ.get("RP_OUT", ROOT / "submissions" / "rank_physical"))
MANIFEST = Path("/home/user/wt2/rank_manifest.json")
R0 = Path("/home/user/wt2/exchange/r0_states.jsonl")
EXCH = Path("/home/user/wt2/exchange")
CAP_S = 1800.0
STRESS_CAP_S = 240.0
FAM_ORDER = ("independent", "mixed", "multiplicative", "shared")


def man():
    return json.loads(MANIFEST.read_text())


def puzzles():
    return {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}


def interleaved(ids, P):
    """Frozen spend order: round-robin over families, manifest order within a family."""
    by = {f: [i for i in ids if P[i].family == f] for f in FAM_ORDER}
    out = []
    while any(by.values()):
        for f in FAM_ORDER:
            if by[f]:
                out.append(by[f].pop(0))
    return out


def jl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in open(path) if l.strip()]


def append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


LEDGER = Path(os.environ.get("RP_LEDGER", ROOT / "submissions" / "rank_physical" / "ledger.jsonl"))


def spent():
    return sum(r["cpu_s"] for r in jl(LEDGER))


def charge(phase, pid, cpu, what=""):
    append(LEDGER, {"phase": phase, "puzzle": pid, "what": what, "cpu_s": round(cpu, 3),
                                  "core": sorted(os.sched_getaffinity(0)), "t": time.time()})


def psha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()[:16]


def summary(rep, pool):
    r = {k: rep[k] for k in ("defs", "closure", "exact_fit", "fit_order", "peaks", "peak_min", "physical",
                             "extra", "rebuilds", "valid")}
    r["virtual"] = len(pool.defs)
    r["prog"] = psha(rep["prog"]) if rep["prog"] else None
    return r


def budget_ok(need, cap):
    s = spent()
    if s + need > cap:
        print(f"budget: spent {s:.1f}s, need ~{need:.0f}s, cap {cap:.0f}s -> stop", flush=True)
        return False
    return True


# ------------------------------------------------------------------------------------------------- fixed
def fixed(args):
    m, P = man(), puzzles()
    r0 = {r["puzzle"]: r for r in jl(R0)}
    ids = args.ids.split(",") if args.ids else interleaved(m["splits"]["pilot_train"], P)
    done = {r["puzzle"] for r in jl(OUT / "fixed.jsonl")}
    for pid in ids:
        if pid in done:
            continue
        p = P[pid]
        if pid not in r0:
            if pid in m["splits"]["pilot_train"]:
                print(pid, "not in r0_states yet; skip", flush=True)
                continue
            # non-pilot (stress-selected / development): derive the sampled indices with one extra pass, charged
            t0 = time.process_time()
            seen = []
            rm.run_loop(p, K=128, nalt=1, hook=lambda d: seen.append(rm.state_hash(d.pool, d.rem)))
            idx = rm.pilot_state_indices(len(seen))
            charge("fixed", pid, time.process_time() - t0, "index pass (non-pilot)")
            r0[pid] = {"indices": idx, "states": [seen[i] for i in idx], "cpu_s": time.process_time() - t0}
        est = 4 * r0[pid]["cpu_s"] + 5
        if not budget_ok(est, args.cap):
            break
        s0 = r0[pid]
        want = set(s0["indices"])
        snaps = {}

        def hook(d):
            if d.index in want:
                sn = d.snapshot()
                dec = rm.Decision(d.index, sn["pool"], sn["rem"], d.t, d.steps, d.c, list(d.prices), d.puzzle,
                                  dict(d.params))
                snaps[d.index] = {"pool": sn["pool"], "rem": sn["rem"], "dec": dec, "index": d.index,
                                  "state": sn["state"]}
        rec = {"puzzle": pid, "family": p.family, "manifest": m["manifest_hash"], "arms": {}}
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1, hook=hook)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("fixed", pid, c, "anchor128+snapshots+squeeze")
        hashes = [snaps[i]["state"] for i in s0["indices"]]
        rec["snap_hash_ok"] = hashes == s0["states"]
        rec["arms"]["anchor128"] = dict(summary(rep, pool), cpu_s=round(c, 3))
        (OUT / "snaps").mkdir(parents=True, exist_ok=True)
        with open(OUT / "snaps" / f"{pid}.pkl", "wb") as fh:
            pickle.dump({"snaps": snaps, "anchor_prog": rep["prog"]}, fh)
        for arm, kw in (("u7_128", dict(K=128, nalt=8, mode="exact", window=3)), ("anchor96", dict(K=96, nalt=1))):
            t0 = time.process_time()
            pool, _, _ = rm.run_loop(p, **kw)
            rep = rp.squeeze_report(p, pool.defs, pool.pos)
            c = time.process_time() - t0
            charge("fixed", pid, c, arm)
            rec["arms"][arm] = dict(summary(rep, pool), cpu_s=round(c, 3))
        append(OUT / "fixed.jsonl", rec)
        a = rec["arms"]
        print(pid, rec["snap_hash_ok"], {k: (v["closure"], v["physical"], v["exact_fit"], v["peak_min"], v["cpu_s"])
                                         for k, v in a.items()}, f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- forks
def forks(args):
    m, P = man(), puzzles()
    fx = {r["puzzle"]: r for r in jl(OUT / "fixed.jsonl")}
    ids = args.ids.split(",") if args.ids else interleaved(m["splits"]["pilot_train"], P)
    if not args.stress:
        assert all(i in m["splits"]["pilot_train"] for i in ids), "non-pilot ids need --stress and a separate RP_OUT"
    done = {(r["puzzle"], r["decision"]) for r in jl(OUT / "forks.jsonl")}
    for pid in ids:
        if pid not in fx:
            continue
        p = P[pid]
        with open(OUT / "snaps" / f"{pid}.pkl", "rb") as fh:
            blob = pickle.load(fh)
        anc = fx[pid]["arms"]["anchor128"]
        for d in sorted(blob["snaps"]):
            if (pid, d) in done:
                continue
            if not budget_ok(0.6 * anc["cpu_s"] * 3 + 3, args.cap):
                return
            sn = blob["snaps"][d]
            t0 = time.process_time()
            cands, info = rp.candidate_actions(sn["dec"])
            feats = {name: rp.features(p, sn["pool"], sn["rem"], ad) for name, _, ad in cands}
            c_gen = time.process_time() - t0
            charge("forks", pid, c_gen, f"d{d} candidates+features")
            cand_hash = rm.candidates_hash([ad for _, _, ad in cands])
            outs = {"anchor": dict(anc, cpu_s=0.0, reused="anchor128 (zero-intervention fork == full anchor)")}
            for name, forced, ad in cands[1:]:
                t0 = time.process_time()
                pool = rm.continue_from(p, sn, forced=forced, K=128, nalt=1)
                rep = rp.squeeze_report(p, pool.defs, pool.pos)
                c = time.process_time() - t0
                charge("forks", pid, c, f"d{d} {name}")
                outs[name] = dict(summary(rep, pool), cpu_s=round(c, 3))
            rec = {"puzzle": pid, "decision": d, "state": sn["state"], "candidates": cand_hash,
                   "alias": info["alias"], "select": {k: v for k, v in info.items() if k != "alias"},
                   "cand_cpu_s": round(c_gen, 3), "actions": {}}
            for name, forced, ad in cands:
                rec["actions"][name] = {"action": rm.chash(ad), "local_writes": len(ad), "features": feats[name],
                                        "outcome": outs[name]}
            rec["rules"] = {"VR": rp.virtual_choice([(n, feats[n]) for n, _, _ in cands]),
                            "PR": rp.pressure_choice([(n, feats[n]) for n, _, _ in cands]),
                            "U7": info["alias"]["u7"]}
            append(OUT / "forks.jsonl", rec)
            for slot, (name, forced, ad) in enumerate(cands):
                o = outs[name]
                status = "observed" if o["valid"] else "invalid"
                row = rm.make_row(
                    manifest=m["manifest_hash"], puzzle=pid, split="train", policy="anchor", iteration=0,
                    state=sn["state"], task="physical", action=rm.chash(ad), candidates=cand_hash,
                    witness=f"rank_physical/forks.jsonl#{pid}:{d}:{name}:prog={o['prog']}",
                    features=[feats[name][k] for k in rp.FEATURE_NAMES], teacher="R5", scope="rollout",
                    units="physical_len", lb=None, ub=o["physical"] if o["valid"] else None, status=status,
                    continuation="anchor", cpu_s=o["cpu_s"], seed=0, verified=bool(o["valid"]))
                row.update(base=float(slot), feature_names=list(rp.FEATURE_NAMES), action_name=name, decision=d,
                           labels={k: o[k] for k in ("closure", "exact_fit", "physical", "extra", "rebuilds",
                                                     "peak_min", "virtual", "defs")},
                           local_writes=len(ad), stress_selected=bool(args.stress))
                append(OUT / ("rows_stress.jsonl" if args.stress else "rows.jsonl"), row)
            print(pid, d, {n: (rec["actions"][n]["local_writes"], outs[n]["closure"], outs[n]["physical"],
                               outs[n]["exact_fit"]) for n in outs}, rec["rules"], f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- u96
def u96(args):
    m, P = man(), puzzles()
    fx = {r["puzzle"]: r for r in jl(OUT / "fixed.jsonl")}
    ids = args.ids.split(",") if args.ids else [i for i in interleaved(m["splits"]["pilot_train"], P) if i in fx]
    done = {r["puzzle"] for r in jl(OUT / "u96.jsonl")}
    for pid in ids:
        if pid in done or pid not in fx:
            continue
        if not budget_ok(fx[pid]["arms"]["u7_128"]["cpu_s"] + 2, args.cap):
            break
        p = P[pid]
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=96, nalt=8, mode="exact", window=3)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("u96", pid, c, "u7_96")
        append(OUT / "u96.jsonl", {"puzzle": pid, "u7_96": dict(summary(rep, pool), cpu_s=round(c, 3))})
        print(pid, rep["closure"], rep["physical"], rep["exact_fit"], round(c, 2), f"spent={spent():.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- stress
def stress(args):
    """Frozen screen: train_pool minus pilot_train/pilot_val, ordered by (max target bit length desc,
    sha256('rank-r5-stress:'+id)); anchor K=128 + squeeze until STRESS_CAP_S of screen CPU is spent."""
    m, P = man(), puzzles()
    s = m["splits"]
    excl = set(s["pilot_train"]) | set(s["pilot_val"])
    pool_ids = [i for i in s["train_pool"] if i not in excl]
    order = sorted(pool_ids, key=lambda i: (-max(P[i].targets).bit_length(),
                                            hashlib.sha256(("rank-r5-stress:" + i).encode()).hexdigest()))
    done = {r["puzzle"] for r in jl(OUT / "stress.jsonl")}
    used = sum(r["cpu_s"] for r in jl(OUT / "stress.jsonl"))
    for pid in order:
        if pid in done:
            continue
        if used >= args.stress_cap or not budget_ok(20, args.cap):
            break
        p = P[pid]
        t0 = time.process_time()
        pool, _, _ = rm.run_loop(p, K=128, nalt=1)
        rep = rp.squeeze_report(p, pool.defs, pool.pos)
        c = time.process_time() - t0
        charge("stress", pid, c, "anchor128 screen")
        used += c
        append(OUT / "stress.jsonl", {"puzzle": pid, "family": p.family, "bits": max(p.targets).bit_length(),
                                      "anchor128": summary(rep, pool), "cpu_s": round(c, 3)})
        print(pid, p.family, rep["closure"], rep["physical"], rep["exact_fit"], rep["peak_min"], round(c, 2),
              f"screen={used:.0f}", flush=True)


# ------------------------------------------------------------------------------------------------- smoke
def smoke(_):
    P = puzzles()
    p = next(x for x in P.values() if x.family == "tiny")
    pool, _, _ = rm.run_loop(p, K=128, nalt=1)
    rep = rp.squeeze_report(p, pool.defs, pool.pos)
    print(p.id, rep["closure"], rep["physical"], rep["exact_fit"], rep["peak_min"], rep["rebuilds"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, f in (("fixed", fixed), ("forks", forks), ("u96", u96), ("stress", stress), ("smoke", smoke)):
        s = sub.add_parser(name)
        s.add_argument("--ids", default="")
        s.add_argument("--cap", type=float, default=CAP_S)
        s.add_argument("--stress-cap", type=float, default=STRESS_CAP_S)
        s.add_argument("--stress", action="store_true", help="forks: write rows_stress.jsonl (stress-selected)")
        s.set_defaults(f=f)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
