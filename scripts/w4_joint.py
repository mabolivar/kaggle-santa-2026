#!/usr/bin/env python3
"""w4_joint CLI (J): rebuild | audit | windows | splice | export | enumerate | replay. Thin wrapper over santa.w4_joint."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

WORK = Path("/home/user/wt3/w4j_work")


def ledger(entry: dict) -> None:
    entry["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(ROOT / "docs/plans/w4_joint-data/cpu_ledger.jsonl", "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def cmd_rebuild(a):
    from santa import rank_baseline as RB
    from santa.io import load_puzzles
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    (WORK / "inc").mkdir(parents=True, exist_ok=True)
    t0 = time.process_time()
    for pid in a.ids:
        out = WORK / "inc" / f"{pid}.json"
        if out.exists():
            continue
        r = RB.run_control(prac[pid], "anchor", 128)
        r["puzzle"] = pid
        out.write_text(json.dumps(r))
        print(pid, r.get("physical"), r.get("virtual"), r.get("sha", "")[:8], round(r["cpu"], 1), flush=True)
    ledger({"mode": "rebuild", "ids": a.ids, "cpu": time.process_time() - t0})


def load_incumbents():
    return {p.stem: json.loads(p.read_text()) for p in sorted((WORK / "inc").glob("*.json"))}


def c14_programs():
    from santa import w4_contract as C
    from santa.io import Puzzle
    import csv
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    ids = man["splits"]["c14_scored"]
    progs = C.read_v19b_rows(WORK / "v19b.csv.xz", allow_ids=ids)
    csv.field_size_limit(10**8)
    pz = {}
    with open(ROOT / "data/puzzles.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["id"] in progs:
                pz[row["id"]] = Puzzle(id=row["id"], starting_values=tuple(json.loads(row["starting_values"])),
                                       targets=tuple(json.loads(row["targets"])), value_limit=int(row["value_limit"]),
                                       registers=int(row.get("registers") or 48))
    return ids, pz, progs


BANDS = [(0, 100), (100, 150), (150, 200), (200, 250), (250, 10**9)]


def band(n):
    for lo, hi in BANDS:
        if lo <= n < hi:
            return f"{lo}-{hi - 1}" if hi < 10**9 else f"{lo}+"


def cmd_audit(a):
    from santa import w4_joint as J
    from santa.io import load_puzzles
    t0 = time.process_time()
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    inc = load_incumbents()
    rows = []
    split_of = {i: "train" for i in man["splits"]["practice_train"]}
    split_of.update({i: "val_once" for i in man["splits"]["practice_val_once"]})
    for pid in sorted(inc):
        prog = [tuple(i) for i in inc[pid]["prog"]]
        r = J.audit_program(prac[pid], prog)
        r.update(id=pid, set="practice_" + split_of[pid], sha=inc[pid]["sha"])
        rows.append(r)
    ids, pz, progs = c14_programs()
    for pid in ids:
        prog = progs[pid]
        r = J.audit_program(pz[pid], prog)
        r.update(id=pid, set="c14_scored", sha=J.program_sha(prog))
        rows.append(r)
    out = ROOT / "docs/plans/w4_joint-data/audit_rows.jsonl"
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    summ = {}
    for sname in ("practice_train", "practice_val_once", "c14_scored", "practice_all"):
        rs = [r for r in rows if r["set"] == sname or (sname == "practice_all" and r["set"].startswith("practice"))]
        tot = sum(r["n_writes"] for r in rs)
        d = dict(n=len(rs), writes=tot, distinct=sum(r["n_distinct"] for r in rs),
                 ceiling=sum(r["ceiling"] for r in rs), puzzles_with_repeats=sum(1 for r in rs if r["ceiling"] > 0),
                 unread_non_target=sum(r["unread_non_target"] for r in rs))
        d["ceiling_pct"] = round(100 * d["ceiling"] / tot, 3)
        byl, byt = {}, {}
        for r in rs:
            for key, tab in ((band(r["n_writes"]), byl), (r["n_targets"] // 5 * 5, byt)):
                e = tab.setdefault(str(key), dict(n=0, writes=0, ceiling=0))
                e["n"] += 1; e["writes"] += r["n_writes"]; e["ceiling"] += r["ceiling"]
        d["by_length_band"] = byl
        d["by_target_count_bin5"] = byt
        summ[sname] = d
    need = man["objective"]["required_saving"]
    summ["scenarios"] = {"required_saving": need, "pct_of_v19b": round(100 * need / man["objective"]["baseline_total"], 3),
                         "wins_500_each": round(need / 500, 2), "wins_250_each": round(need / 250, 2),
                         "share_f_needs_reduction_pct": {str(f): round(10.0 / f, 1) for f in (1.0, 0.75, 0.5, 0.25)}}
    (ROOT / "docs/plans/w4_joint-data/audit_summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True))
    ledger({"mode": "audit", "cpu": time.process_time() - t0})
    print(json.dumps(summ, indent=1, sort_keys=True))


def train_incumbents():
    from santa.io import load_puzzles
    man = json.load(open(ROOT / "docs/plans/w4_manifest.json"))
    prac = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    inc = load_incumbents()
    return [(pid, prac[pid], [tuple(i) for i in inc[pid]["prog"]]) for pid in man["splits"]["practice_train"]]


def cmd_windows(a):
    from santa import w4_joint as J
    t0 = time.process_time()
    rows, none = [], []
    for pid, pz, prog in train_incumbents():
        ws = J.freeze_windows(pz, prog)
        for w in ws:
            wi = J.window_info(pz, prog, w["s"], w["e"])
            w.update(id=pid, length=len(prog), n_live_in=len(wi["A"]), demands=wi["demands"], prefix_hash=wi["prefix_hash"])
            rows.append(w)
        if len(ws) < 2:
            none.append((pid, [w["kind"] for w in ws]))
    out = ROOT / "docs/plans/w4_joint-data/windows_train.jsonl"
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    ledger({"mode": "windows", "cpu": time.process_time() - t0})
    print(len(rows), "windows; parents missing a window:", none)


def cmd_identity(a):
    from santa import w4_joint as J
    t0 = time.process_time()
    res = []
    for pid, pz, prog in train_incumbents():
        defs, pos, order, exact = J.prog_dag(pz, prog)
        base = J.program_sha(prog)
        for line in (ROOT / "docs/plans/w4_joint-data/windows_train.jsonl").read_text().splitlines():
            w = json.loads(line)
            if w["id"] != pid:
                continue
            wi = J.window_info(pz, prog, w["s"], w["e"])
            pools, _ = J.build_pool(pz, defs, wi)
            nd = J.arm_B(pools, wi["demands"])
            d2, p2 = J.splice_dag(defs, pos, wi, nd)
            info = {}
            new = J.full_program(pz, d2, p2, info)
            res.append(dict(id=pid, kind=w["kind"], s=w["s"], e=w["e"], same_sha=new is not None and J.program_sha(new) == base,
                            len_new=None if new is None else len(new), len_base=len(prog), window_writes=w["e"] - w["s"],
                            union_cost=len(nd)))
    (ROOT / "docs/plans/w4_joint-data/identity_splice.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in res))
    ledger({"mode": "identity", "cpu": time.process_time() - t0})
    print(len(res), "identity splices; identical sha:", sum(r["same_sha"] for r in res), "union==window:",
          sum(r["union_cost"] == r["window_writes"] for r in res))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rebuild")
    r.add_argument("ids", nargs="+")
    r.set_defaults(fn=cmd_rebuild)
    sub.add_parser("audit").set_defaults(fn=cmd_audit)
    sub.add_parser("windows").set_defaults(fn=cmd_windows)
    sub.add_parser("identity").set_defaults(fn=cmd_identity)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
