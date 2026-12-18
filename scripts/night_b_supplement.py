"""Night lane B supplementary tables, requested after the freeze (director comment 7829594963 via the coordinator).

Not part of the frozen decision: it does not change the protocol, the governing rule or scripts/night_b_report.py.
It only re-reads B_eval/rows.jsonl and B_baseline.json (no reruns, no new IDs) and reports, per seed, on the 14
exposed rows, starting from the best pre-existing subtotal (min of v19b and the banked row per ID):
  R0 alone        sum max(0, best - R0)
  restarts alone  sum max(0, best - control)
  method advantage = R0 alone - restarts alone
  either arm      sum max(0, best - min(R0, control))           (best available combination)
  R0 after restarts = either arm - restarts alone = sum max(0, min(best, control) - R0)
and the IDs where R0 adds after restarts, plus which seed-0 R0-added IDs repeat in seed 1.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import night_b_r0_portfolio as B  # noqa: E402
import w6_r0_confirm as C  # noqa: E402


def main():
    L = C.Ledger(B.LEDGER, f"supplement pid{os.getpid()}")
    base = B.load_baseline()
    rows = [json.loads(l) for l in (B.EVAL_OUT / "rows.jsonl").read_text().splitlines() if l.strip()]
    R = {(r["seed"], r["parent"]): r for r in rows}
    best_sub = sum(base[p]["best_preexisting_len"] for p in B.C14)
    out, added = [], {}
    out.append(f"Best pre-existing subtotal over the 14 exposed IDs: {best_sub} "
               f"(v19b {sum(base[p]['v19b_len'] for p in B.C14)}; banked rows -20).\n")
    out.append("| seed | pairs present / valid | R0 alone | restarts alone | method advantage (R0 - restarts) |"
               " either arm (subtotal) | R0 after restarts | IDs where R0 adds | signed raw ctl-R0 post (sum) |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for s in B.SEEDS:
        uR = uC = uE = add = raw = 0
        ids_add, n, nv = [], 0, 0
        for pid in B.C14:
            r = R.get((s, pid))
            if r is None:
                continue
            n += 1
            nv += r["valid"]
            b = base[pid]["best_preexisting_len"]
            a, c = r["R0"]["post_len"], r["control"]["post_len"]
            uR += max(0, b - a)
            uC += max(0, b - c)
            uE += max(0, b - min(a, c))
            g = max(0, min(b, c) - a)
            add += g
            raw += c - a
            if g > 0:
                ids_add.append(f"{pid[-4:]} (+{g})")
        added[s] = [x.split()[0] for x in ids_add]
        out.append(f"| {s} | {n}/{nv} | {uR} | {uC} | {uR - uC:+d} | {uE} ({best_sub - uE}) | {add} |"
                   f" {', '.join(ids_add) or 'none'} | {raw:+d} |")
    if 0 in added and 1 in added:
        rep = [x for x in added[0] if x in added[1]]
        out.append(f"\nSeed-0 R0-after-restarts IDs repeating in seed 1: {rep or 'none'} "
                   f"(of {added[0]}); seed-1-only: {[x for x in added[1] if x not in added[0]] or 'none'}")
    txt = "\n".join(out) + "\n"
    (B.NIGHT / "B_supplement.md").write_text(txt)
    L.charge("supplement tables (no compute beyond arithmetic)")
    print(txt)


if __name__ == "__main__":
    main()
