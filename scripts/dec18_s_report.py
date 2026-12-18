#!/usr/bin/env python
"""Dec18 lane S report: implements the frozen S_manifest.json scoring; replays every saved program."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import w5_contract as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.verify import check_program  # noqa: E402

D = ROOT / "docs/plans/dec18"
man = json.loads((D / "S_manifest.json").read_text())
ORDER = man["parents"]["order"]
SEEDS = man["seeds"]
c0 = time.process_time()
rows = {json.loads(l)["parent"]: json.loads(l) for l in (D / "S_rows.jsonl").read_text().splitlines() if l.strip()}
events = [json.loads(l) for l in (D / "S_events.jsonl").read_text().splitlines() if l.strip()]

# replay every saved program
P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv") if x.id in set(ORDER)}
n_prog, mism = 0, []
for l in (D / "S_programs.jsonl").read_text().splitlines():
    d = json.loads(l)
    n_prog += 1
    try:
        n = check_program(P[d["parent"]], d["program"])
        if n != d["len"] or W.program_sha(d["program"]) != d["sha256"]:
            mism.append((d["parent"], d["sha256"][:12]))
    except Exception as e:  # noqa: BLE001
        mism.append((d["parent"], d["sha256"][:12], repr(e)[:80]))

out = []
out.append("| parent | pool | pool lens (sources) | a in | b in | (a) s2/s3/s4 (mean) | (b) s2/s3/s4 (mean) | "
           "(c) s2/s3/s4 (mean) | (c) selected / final from | c vs a | c vs b | flags |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
sav = {"a": {}, "b": {}}
flags_total = 0
complete = []
for pid in ORDER:
    r = rows.get(pid)
    if r is None:
        out.append(f"| {pid[-4:]} | missing | | | | | | | | | | |")
        continue
    if not r["valid"]:
        out.append(f"| {pid[-4:]} | invalid: {r.get('issues')} | | | | | | | | | | |")
        continue
    complete.append(pid)
    lens = {c["sha256"]: c["len"] for c in r["pool"]}
    pool_s = ", ".join(f"{c['len']} ({'/'.join(c['sources'])})" for c in r["pool"])
    S = r["seeds"]
    fmt = lambda k: "/".join(str(S[str(s)][k]["len"]) for s in SEEDS) + f" ({r[k + '_mean']:.2f})"
    fl = []
    for s in SEEDS:
        ss = S[str(s)]
        for k in "ab":
            fl += ss[k]["flags"]
        for pr in ss["c"]["probes"]:
            fl += pr["flags"]
        if ss["c"].get("continuation"):
            fl += ss["c"]["continuation"]["flags"]
    flags_total += len(fl)
    shared = []
    if r["a_input"] == r["b_input"]:
        shared.append("a=b shared")
    if r["pool_size"] == 1:
        shared.append("c=a singleton")
    sel = "/".join((f"{lens[S[str(s)]['c']['selected']]}" if S[str(s)]['c']['selected'] else "-") + ":" +
                   str(S[str(s)]["c"].get("final_from", "")).replace("probe ", "p") for s in SEEDS)
    for k in "ab":
        sav[k][pid] = r[k + "_mean"] - r["c_mean"]
    out.append(f"| {pid[-4:]} | {r['pool_size']} | {pool_s} | {lens[r['a_input']]} | {lens[r['b_input']]} | "
               f"{fmt('a')} | {fmt('b')} | {fmt('c')} | {sel} | {sav['a'][pid]:+.2f} | {sav['b'][pid]:+.2f} | "
               f"{'; '.join(shared + fl) or '-'} |")

summ = []
gates = {}
for k in "ab":
    v = sav[k]
    w = sorted([x for x in v.values() if x > 0], reverse=True)
    W_, T_, L_ = sum(x > 0 for x in v.values()), sum(x == 0 for x in v.values()), sum(x < 0 for x in v.values())
    tot = sum(v.values())
    ex1 = tot - (w[0] if w else 0)
    ex2 = tot - sum(w[:2])
    gates[k] = W_ >= 3 and ex1 > 0
    summ.append(f"- (c) vs ({k}): W/T/L {W_}/{T_}/{L_}; sum {tot:+.2f}; excl. largest win {ex1:+.2f}; "
                f"excl. top two {ex2:+.2f}; gate (>=3 wins and excl-largest > 0): {gates[k]}")
tot_means = {k: sum(rows[p][k + "_mean"] for p in complete) for k in "abc"}
cpu = sum(json.loads(l)["cpu_s"] for l in (D / "S_ledger.jsonl").read_text().splitlines() if l.strip())
pc = {p: rows[p]["pool_cost"] for p in complete}
summ.append(f"- Complete valid parents: {len(complete)}/{len(ORDER)}; missing/invalid: "
            f"{[p for p in ORDER if p not in complete]}; non-start events: "
            f"{[e for e in events if e['event'] not in ('start', 'end')]}")
summ.append(f"- Totals of seed means: (a) {tot_means['a']:.2f}, (b) {tot_means['b']:.2f}, (c) {tot_means['c']:.2f}")
summ.append(f"- LNS CPU/wall/limit flags (>10%): {flags_total}; replayed programs: {n_prog}; replay mismatches: "
            f"{len(mism)} {mism}")
summ.append("- Common pool construction cost (from J rows, NOT charged to S): r0 "
            f"{sum(v['r0_cpu'] for v in pc.values()):.1f}, A incl r0 {sum(v['A_construction_cpu_incl_r0'] for v in pc.values()):.1f}, "
            f"B incl r0 {sum(v['B_construction_cpu_incl_r0'] for v in pc.values()):.1f}, union (A+B-r0) "
            f"{sum(v['union_cpu'] for v in pc.values()):.1f} CPU-s; per parent union: "
            + ", ".join(f"{p[-4:]} {v['union_cpu']:.0f}" for p, v in pc.items()))
adv = len(complete) == len(ORDER) and gates["a"] and gates["b"]
summ.append(f"- Advance rule (complete valid coverage AND gate vs (a) AND gate vs (b)): {'ADVANCE' if adv else 'DO NOT ADVANCE'}")
summ.append(f"- S ledger total process CPU (before this report): {cpu:.1f} CPU-s; report CPU {time.process_time() - c0:.1f}")
txt = "\n".join(out + [""] + summ) + "\n"
(D / "S_report_tables.md").write_text(txt)
print(txt)
