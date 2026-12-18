"""Night lane J report: replays every saved program, applies the frozen decision rule, writes J_results.md tables.

  taskset -c 3 python scripts/night_j_report.py > docs/plans/night/J_report_tables.md
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import night_j_two_stage as J  # noqa: E402
from santa import w5_contract as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402


def main():
    L = J.Ledger(J.LEDGER, f"report pid{os.getpid()}")
    rows = [json.loads(l) for l in (J.EVAL_OUT / "rows.jsonl").read_text().splitlines() if l.strip()]
    events = [json.loads(l) for l in (J.EVAL_OUT / "events.jsonl").read_text().splitlines() if l.strip()]
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in J.EVAL_PARENTS}
    progs = [json.loads(l) for l in (J.EVAL_OUT / "programs.jsonl").read_text().splitlines() if l.strip()]
    bad = []
    for g in progs:
        n = check_program(P[g["parent"]], g["program"])
        if n != g["len"] or W.program_sha(g["program"]) != g["sha256"]:
            bad.append((g["parent"], g["arm"], g.get("seed"), g["stage"]))
    L.charge("report: replay of every saved program", n_programs=len(progs), mismatches=len(bad))

    out = []
    pr = out.append
    pr("| parent | inc | plain R0 | A pre | B pre | B choice | T_B CPU | A restarts elig/run | A post s0/s1 (mean) "
       "| B post s0/s1 (mean) | save pre | save post | flags |")
    pr("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    tot_pre = tot_post = 0.0
    saves, genuine_post, genuine_pre = [], 0.0, 0.0
    fails = {"invalid": 0, "finished_after_ceiling": 0, "not_started_ceiling": 0}
    lns_flags = 0
    for r in rows:
        b, a, ln = r["B"], r["A"], r["lns"]
        for st, c in b["stage2_status"].items():
            if st in fails:
                fails[st] += c
        fails["invalid"] += sum(1 for m in r["plain_R0"]["menu"] if m[3] == "invalid")
        fl = []
        for k, v in ln.items():
            if v.get("lns_flags") and not v.get("shared_with"):
                lns_flags += 1
                fl.append(f"{k}:{';'.join(v['lns_flags'])}")
        if r["issues"]:
            fl.append(f"issues:{len(r['issues'])}")
        if r["same_chosen_program"]:
            fl.append("same program (shared LNS)")
        choice = f"s{b['chosen_stage']}/{b['chosen_branch']}/{b['chosen_kind']}" + (" *2nd*" if b["genuine_second_choice"] else "")
        pr(f"| {r['parent'][-4:]} | {r['incumbent']} | {r['plain_R0']['len']} | {a['pre_len']} | {b['pre_len']} | {choice} "
           f"| {b['T']:.0f} | {a['restarts_eligible']}/{a['restarts_run']} "
           f"| {ln['A_s0']['post_len']}/{ln['A_s1']['post_len']} ({r['A_post_mean']:.1f}) "
           f"| {ln['B_s0']['post_len']}/{ln['B_s1']['post_len']} ({r['B_post_mean']:.1f}) "
           f"| {r['save_pre']:+d} | {r['save_post_mean']:+.1f} | {', '.join(fl) or '-'} |")
        tot_pre += r["save_pre"]
        tot_post += r["save_post_mean"]
        saves.append((r["save_post_mean"], r["parent"]))
        if b["genuine_second_choice"]:
            genuine_post += r["save_post_mean"]
            genuine_pre += r["save_pre"]
    wins = [s for s in saves if s[0] > 0]
    largest = max(wins) if wins else None
    excl = tot_post - (largest[0] if largest else 0.0)
    top2 = sorted(wins, reverse=True)[:2]
    excl2 = tot_post - sum(s[0] for s in top2)
    a_post = sum(r["A_post_mean"] for r in rows)
    b_post = sum(r["B_post_mean"] for r in rows)
    r0_pre = sum(r["plain_R0"]["len"] for r in rows)
    b_pre = sum(r["B"]["pre_len"] for r in rows)
    a_pre = sum(r["A"]["pre_len"] for r in rows)
    n_gen = sum(1 for r in rows if r["B"]["genuine_second_choice"])
    issues = sum(len(r["issues"]) for r in rows) + len(bad)
    missing = [p for p in J.EVAL_PARENTS if p not in {r["parent"] for r in rows}]
    stops = [e for e in events if e.get("event") == "stop"]
    c1 = len(wins) >= 3
    c2 = excl > 0
    c3 = issues == 0
    pr("")
    pr(f"- Parents complete: {len(rows)}/9; missing: {missing or 'none'}; stop events: {stops or 'none'}")
    pr(f"- Totals pre-LNS: plain R0 {r0_pre}, A {a_pre}, B {b_pre} (B vs plain R0 {r0_pre - b_pre:+d}, B vs A {tot_pre:+.0f})")
    pr(f"- Totals post-LNS seed means: A {a_post:.1f}, B {b_post:.1f}; savings B vs A {tot_post:+.1f} "
       f"({100 * tot_post / a_post:.2f}% of A)")
    pr(f"- Winning parents (B strictly better post-LNS mean): {len(wins)} {[p[-4:] for _, p in sorted(wins, reverse=True)]}; "
       f"losing: {sum(1 for s in saves if s[0] < 0)}; ties: {sum(1 for s in saves if s[0] == 0)}")
    pr(f"- Savings without largest win ({largest[1][-4:] if largest else '-'} {largest[0] if largest else 0:+.1f}): {excl:+.1f}; "
       f"without top two: {excl2:+.1f}")
    pr(f"- B chose a genuine second choice (stage 2, nonbaseline second commitment) on {n_gen}/{len(rows)} parents; "
       f"savings on those parents: pre {genuine_pre:+.0f} of {tot_pre:+.0f}, post {genuine_post:+.1f} of {tot_post:+.1f}"
       + (f" (fraction {genuine_post / tot_post:.2f})" if tot_post else ""))
    pr(f"- Branch failures: {fails}; LNS CPU/wall flags (>10%): {lns_flags}; validity issues: {issues}; "
       f"replay mismatches: {len(bad)} {bad}")
    pr(f"- Decision gates: >=3 wins {c1}; positive without largest {c2}; no validity issues {c3} -> "
       + ("PROPOSE FURTHER STUDY" if (c1 and c2 and c3) else "STOP deeper rollout expansion (no incremental gain)" if not (c1 and c2) else "HOLD (validity)")
       + ("" if not missing else " [incomplete screen: descriptive only]"))
    L.charge("report: tables")
    pr(f"- Ledger total process CPU (incl. this report): {J.ledger_total():.1f} / 12,600")
    print("\n".join(out))


if __name__ == "__main__":
    main()
