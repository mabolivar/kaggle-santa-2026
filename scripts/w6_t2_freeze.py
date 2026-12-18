"""Wave 6 T2 freeze: build the 18 builder snapshots, their frozen Wave 5 menus and the pair choice.

Writes docs/plans/w6_t2/pairs.json. Views no completion and no proof outcome (only menus and legality).
Run: taskset -c 3 env PYTHONPATH=src python scripts/w6_t2_freeze.py
"""
from __future__ import annotations

import json
import resource
import sys
import time
from pathlib import Path

from santa import w5_contract as W
from santa import w6_t2 as T
from santa.w5_generate import GroupGenerator, NAME as GEN_NAME

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/plans/w6_t2"


def main():
    c0 = time.process_time()
    pz = T.load_dev(ROOT / "data/practice_puzzles.csv")
    pairs, states = [], []
    for pid in T.DEV_IDS:
        root = W.root_state(pz[pid])
        b0 = W.builder_step(root)
        succ = W.apply(root, b0)
        for role, s in (("root", root), ("builder_successor", succ)):
            gen = GroupGenerator()                       # fresh generator per state (stateless anyway)
            rec = {"pair_id": f"{pid}:{role}", "parent": pid, "role": role, "state": s.record(),
                   "done": s.done, "remaining": list(s.remaining)}
            if s.done:
                rec.update(status="excluded", exclusion="state already finished")
                pairs.append(rec)
                continue
            base = W.builder_step(s)
            try:
                menu = gen.propose(s, T.MENU_CAPS)
            except Exception as e:  # recorded, never replaced
                rec.update(status="excluded", exclusion=f"generator error: {e!r}", baseline=base.record())
                pairs.append(rec)
                continue
            rec["menu"] = [{**p.record(), "menu_key": T.menu_key(p)} for p in menu]
            rec["menu_has_baseline"] = base.plan_id in {p.plan_id for p in menu}
            rec["baseline"] = {**base.record(), "menu_key": T.menu_key(base)}
            sel = T.select_pair(s, menu, base)
            rec["option_exclusions"] = sel["exclusions"]
            rec["legal_nonbaseline_order"] = sel["order"]
            if sel["alt"] is None:
                rec.update(status="excluded", exclusion="no legal nonbaseline option in the menu")
                pairs.append(rec)
                continue
            alt = sel["alt"]
            rec["alt"] = {**alt.record(), "menu_key": sel["alt_key"]}
            G = T.residual_group(s, [base, alt])
            rec["group"] = G
            if not G or len(G) > T.GROUP_MAX:
                rec.update(status="unsupported", exclusion=f"residual group size {len(G)} (empty or > {T.GROUP_MAX})")
            else:
                rec["status"] = "supported"
            pairs.append(rec)
    doc = {"stem": T.STEM, "generator": GEN_NAME, "menu_caps": T.MENU_CAPS, "group_max": T.GROUP_MAX,
           "note": "builder snapshots for calibration (root + unchanged-builder successor); NOT student-visited "
                   "DAgger evidence", "dev_ids": list(T.DEV_IDS), "pairs": pairs}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pairs.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    ru = resource.getrusage(resource.RUSAGE_SELF)
    cpu = ru.ru_utime + ru.ru_stime
    T.jl_append(OUT / "ledger.jsonl", {"label": "freeze: build pairs.json (menus, no outcomes)", "cpu_s": round(cpu, 3)})
    from collections import Counter
    print(json.dumps(Counter(p["status"] for p in pairs)), f"cpu={cpu:.1f}", f"inner={time.process_time()-c0:.1f}",
          file=sys.stderr)
    for p in pairs:
        print(p["pair_id"], p["status"], p.get("exclusion", ""), "group", p.get("group"),
              "k", len(p.get("baseline", {}).get("writes", [])), len(p.get("alt", {}).get("writes", [])),
              "excl_opts", len(p.get("option_exclusions", [])))


if __name__ == "__main__":
    main()
