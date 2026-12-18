"""Night lane B decision tables (frozen with docs/plans/night/B_manifest.json before any c14 outcome).

Per ID and seed (post-LNS governs, pre-LNS reported alongside):
  v      = v19b row length (replayed, B_baseline.json)
  best   = best pre-existing verified row = min(v19b, banked row if any)
  raw    = control - R0                                  (positive = R0 shorter)
  inc    = max(0, v - R0) - max(0, v - control)          (incremental portfolio value of R0 over matched restarts)
  uniqR0 = max(0, best - R0),  uniqC = max(0, best - control),  uinc = uniqR0 - uniqC
An invalid or missing arm retains v19b (both stages) and is listed as a failure.
Aggregates over seed 0 (primary): sums, sums without the largest positive term ("largest winner"), and without the
top two. Seed 1 is reported separately and never enters the decision.
GOVERNING: ADVANCE as a scoring component iff all 14 seed-0 pairs are present and valid AND
  sum(inc_post, seed 0) minus its largest positive term > 0. Otherwise DO NOT ADVANCE.
Winners: every saved program strictly shorter than its v19b row is replayed with check_program and persisted with
full sha256 and provenance to B_winners.jsonl.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import night_b_r0_portfolio as B  # noqa: E402
import w5_g3_root as G3  # noqa: E402
import w6_r0_confirm as C  # noqa: E402
from santa.verify import check_program  # noqa: E402


def drop_top(vals, k):
    v = sorted(vals, reverse=True)
    dropped = [x for x in v[:k] if x > 0]
    return sum(vals) - sum(dropped), dropped


def fmt(x):
    return f"{x:+d}" if isinstance(x, int) else f"{x:+.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=B.EVAL_OUT)
    ap.add_argument("--test", action="store_true", help="test rows: baseline_len stands in for v19b, no banked")
    ap.add_argument("--md", type=Path, default=B.NIGHT / "B_tables.md")
    a = ap.parse_args()
    a.dir, a.md = a.dir.resolve(), a.md.resolve()
    L = C.Ledger(B.LEDGER, f"report pid{os.getpid()}")
    rows = [json.loads(l) for l in (a.dir / "rows.jsonl").read_text().splitlines() if l.strip()] \
        if (a.dir / "rows.jsonl").exists() else []
    R = {(r["seed"], r["parent"]): r for r in rows}
    if a.test:
        ids = sorted({r["parent"] for r in rows})
        base = {pid: {"v19b_len": next(r["baseline_len"] for r in rows if r["parent"] == pid)} for pid in ids}
        for pid in ids:
            base[pid]["best_preexisting_len"] = base[pid]["v19b_len"]
        seeds = sorted({r["seed"] for r in rows})
        P = B.read_puzzles_filtered(B.PRACTICE_CSV, ids, B.PRACTICE_SHA)
    else:
        ids, seeds = B.C14, B.SEEDS
        base = B.load_baseline()
        P = B.read_puzzles_filtered(B.PUZZLES_CSV, ids, B.PUZZLES_SHA)

    out, per = [], {}
    for s in seeds:
        out.append(f"\n### Seed {s}{' (PRIMARY)' if s == seeds[0] else ' (secondary, not governing)'}\n")
        out.append("| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post |"
                   " raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for k, pid in enumerate(ids):
            v, bst = base[pid]["v19b_len"], base[pid]["best_preexisting_len"]
            r = R.get((s, pid))
            if r is None:
                out.append(f"| {k} | {pid} | {v} | {bst} | | | | | | | missing | | | | | | no |")
                continue
            a0, c0 = r["R0"]["pre_len"], r["control"]["pre_len"]
            a1, c1 = r["R0"]["post_len"], r["control"]["post_len"]
            d = {"raw_pre": c0 - a0, "raw_post": c1 - a1,
                 "inc_pre": max(0, v - a0) - max(0, v - c0), "inc_post": max(0, v - a1) - max(0, v - c1),
                 "uR0": max(0, bst - a1), "uC": max(0, bst - c1), "valid": r["valid"],
                 "R0_post": a1, "ctl_post": c1, "R0_pre": a0, "ctl_pre": c0}
            d["uinc"] = d["uR0"] - d["uC"]
            per[(s, pid)] = d
            out.append(f"| {k} | {pid} | {v} | {bst} | {r['first']} | {r['matched_T']:.1f} | {a0} | {c0} | {a1} | {c1} |"
                       f" {d['raw_post']:+d} | {d['inc_pre']:+d} | {d['inc_post']:+d} | {d['uR0']} | {d['uC']} |"
                       f" {d['uinc']:+d} | {'yes' if r['valid'] else 'NO'} |")

    s0 = seeds[0]
    prim = [per[(s0, pid)] for pid in ids if (s0, pid) in per]
    n_valid = sum(1 for d in prim if d["valid"])
    complete = len(prim) == len(ids) and n_valid == len(ids)
    out.append("\n### Seed-0 aggregates\n")
    out.append("| quantity | sum | without largest | without top two |")
    out.append("|---|---|---|---|")
    agg = {}
    for key, name in (("inc_post", "incremental vs v19b, post-LNS (GOVERNING)"), ("inc_pre", "incremental vs v19b, pre-LNS"),
                      ("raw_post", "raw control - R0, post-LNS"), ("raw_pre", "raw control - R0, pre-LNS"),
                      ("uinc", "unique incremental over best pre-existing, post-LNS"),
                      ("uR0", "R0 unique savings over best pre-existing, post-LNS"),
                      ("uC", "control unique savings over best pre-existing, post-LNS")):
        vals = [d[key] for d in prim]
        s1, dr1 = drop_top(vals, 1)
        s2, dr2 = drop_top(vals, 2)
        agg[key] = {"sum": sum(vals), "drop1": s1, "dropped1": dr1, "drop2": s2, "dropped2": dr2}
        out.append(f"| {name} | {sum(vals):+d} | {s1:+d} (dropped {dr1}) | {s2:+d} (dropped {dr2}) |")
    W = [pid for pid in ids if (s0, pid) in per and per[(s0, pid)]["inc_post"] > 0]
    Lz = [pid for pid in ids if (s0, pid) in per and per[(s0, pid)]["inc_post"] < 0]
    out.append(f"\nSeed-0 incremental W/T/L post-LNS: {len(W)}/{len(prim) - len(W) - len(Lz)}/{len(Lz)}"
               f" (wins {W}, losses {Lz})")
    fails = [(s, pid, arm, r[arm].get("fallback"), r[arm].get("error") or r["R0"].get("reason"))
             for (s, pid), r in R.items() for arm in ("R0", "control") if not r[arm]["valid"]]
    missing0 = [pid for pid in ids if (s0, pid) not in R]
    out.append("\n### Failures (arm retained v19b; block advancement if seed 0)\n")
    out.append("none" if not fails else "\n".join(f"- seed {f[0]} {f[1]} {f[2]}: {f[3]}; {f[4]}" for f in fails))
    out.append(f"\nMissing seed-0 pairs: {missing0 or 'none'}")
    gov = complete and agg["inc_post"]["drop1"] > 0
    out.append("\n### Frozen decision rule\n")
    out.append(f"- all {len(ids)} seed-0 pairs present and valid: **{complete}** ({n_valid} valid, {len(missing0)} missing)")
    out.append(f"- seed-0 incremental post-LNS without the largest winner > 0: **{agg['inc_post']['drop1'] > 0}** "
               f"({agg['inc_post']['drop1']:+d})")
    out.append(f"\n**Verdict: {'ADVANCE as a scoring component' if gov else 'DO NOT ADVANCE as a scoring component'}**")

    if not a.test:
        out.append("\n### Six banked rows (compared separately; old wins never count as new)\n")
        out.append("| ID | v19b | banked | R0 post s0 | ctl post s0 | R0 vs banked | ctl vs banked |")
        out.append("|---|---|---|---|---|---|---|")
        for pid in ids:
            b = base[pid].get("banked")
            if not b:
                continue
            d = per.get((s0, pid))
            if d is None:
                out.append(f"| {pid} | {base[pid]['v19b_len']} | {b['len']} | missing | missing | | |")
                continue
            out.append(f"| {pid} | {base[pid]['v19b_len']} | {b['len']} | {d['R0_post']} | {d['ctl_post']} |"
                       f" {b['len'] - d['R0_post']:+d} | {b['len'] - d['ctl_post']:+d} |")

    # winners: replay every saved program strictly shorter than v19b and persist with provenance
    winners = []
    pf = a.dir / "programs.jsonl"
    if pf.exists():
        for line in pf.read_text().splitlines():
            g = json.loads(line)
            v = base[g["parent"]]["v19b_len"]
            if g["len"] >= v:
                continue
            n = check_program(P[g["parent"]], [tuple(i) for i in g["program"]])
            sh = G3.sha(g["program"])
            winners.append({"id": g["parent"], "len": n, "sha256": sh, "v19b_len": v,
                            "best_preexisting_len": base[g["parent"]]["best_preexisting_len"],
                            "beats_best_preexisting": n < base[g["parent"]]["best_preexisting_len"],
                            "replay_ok": n == g["len"] and sh == g["sha"],
                            "provenance": {"lane": "night-B", "file": str(pf.relative_to(ROOT)), "pair": g["pair"],
                                           "seed": g["seed"], "arm": g["arm"], "stage": g["stage"]},
                            "program": g["program"]})
    wf = (a.dir / "winners.jsonl") if a.test else (B.NIGHT / "B_winners.jsonl")
    wf.write_text("".join(json.dumps(w) + "\n" for w in winners))
    best_by_id = {}
    for pid in ids:
        cands = [(base[pid]["best_preexisting_len"], "pre-existing")] + \
                [(w["len"], f"{w['provenance']['arm']} s{w['provenance']['seed']} {w['provenance']['stage']}")
                 for w in winners if w["id"] == pid and w["replay_ok"]]
        best_by_id[pid] = min(cands)
    out.append(f"\n### Winners persisted: {len(winners)} programs shorter than v19b, "
               f"{sum(w['beats_best_preexisting'] for w in winners)} shorter than the best pre-existing row, "
               f"replay ok {sum(w['replay_ok'] for w in winners)}/{len(winners)} -> {wf.relative_to(ROOT)}\n")
    out.append("Exposed-subset arithmetic only (not a method effect, not a portfolio verification):")
    out.append(f"- v19b sum over these IDs: {sum(base[p]['v19b_len'] for p in ids)}; best pre-existing: "
               f"{sum(base[p]['best_preexisting_len'] for p in ids)}; best verified incl. this lane (any arm/seed): "
               f"{sum(best_by_id[p][0] for p in ids)}")
    out.append("| ID | best pre-existing | best now | source |")
    out.append("|---|---|---|---|")
    for pid in ids:
        out.append(f"| {pid} | {base[pid]['best_preexisting_len']} | {best_by_id[pid][0]} | {best_by_id[pid][1]} |")

    a.md.write_text("\n".join(out) + "\n")
    (a.md.with_suffix(".json")).write_text(json.dumps({"aggregates_seed0": agg, "complete_seed0": complete,
                                                      "n_valid_seed0": n_valid, "missing_seed0": missing0,
                                                      "failures": fails, "verdict_advance": gov,
                                                      "per": {f"{s}|{pid}": d for (s, pid), d in per.items()},
                                                      "best_by_id": best_by_id}, indent=1) + "\n")
    L.charge("report: tables + winner replays")
    print("\n".join(out))


if __name__ == "__main__":
    main()
