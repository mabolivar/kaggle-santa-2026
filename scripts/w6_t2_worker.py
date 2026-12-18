"""Wave 6 T2 worker: ONE fresh-process job, result as one JSON line on stdout.

  proof    <pair_id> <action base|alt> <tier_s>   one Pulse query on the action's successor for the pair's group
  physical <pair_id> <action base|alt>            builder completion + allocator + check_program + LNS seeds 0-2
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

from santa import w5_contract as W
from santa import w6_t2 as T

ROOT = Path(__file__).resolve().parents[1]


def load(pair_id):
    doc = json.loads((ROOT / "docs/plans/w6_t2/pairs.json").read_text())
    rec = next(p for p in doc["pairs"] if p["pair_id"] == pair_id)
    pz = T.load_dev(ROOT / "data/practice_puzzles.csv")[rec["parent"]]
    s = W.state_from_record(rec["state"], pz)
    plans = {}
    for a in ("baseline", "alt"):
        r = rec[a]
        p = W.make_plan(r["writes"], r["kind"], r["source"], r["covers"], r["meta"])
        if p.plan_id != r["plan_id"] or T.menu_key(p) != r["menu_key"]:
            raise W.ContractError(f"{pair_id} {a}: plan identity mismatch on reload")
        plans["base" if a == "baseline" else "alt"] = p
    return rec, pz, s, plans


def main():
    mode, pair_id, action = sys.argv[1], sys.argv[2], sys.argv[3]
    c0, w0 = time.process_time(), time.monotonic()
    out = {"mode": mode, "pair_id": pair_id, "action": action}
    try:
        rec, pz, s, plans = load(pair_id)
        p = plans[action]
        out["plan_id"] = p.plan_id
        if mode == "proof":
            tier = float(sys.argv[4])
            out["tier"] = tier
            out.update(T.action_cost(s, p, rec["group"], tier))
        elif mode == "physical":
            out.update(T.physical_branch(pz, s, p))
        else:
            raise ValueError(mode)
        out["error"] = None
    except Exception as e:  # recorded as an error row; never retried
        out["error"] = repr(e)
        out["traceback"] = traceback.format_exc()[-2000:]
    out["job_cpu"] = round(time.process_time() - c0, 4)
    out["job_wall"] = round(time.monotonic() - w0, 4)
    print(json.dumps(out, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
