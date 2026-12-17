#!/usr/bin/env python3
"""Practice label probe (L Phase 2): exact first-write labels on J's frozen train windows, to measure signal and cost.

Scope: fixed_window / relaxed unlimited-register (helper_pulse.decide), the same oracle as T's and J's T arm.
State = J window entry (registers, demands); candidates = J's offered first writes MINUS writes offered only by the T plan
(oracle-only candidates are never injected). Q(a) = 1 + |D'| + h'(A + {r}, D') where h' = optimal paid helpers (decide, iterative
deepening, so helper_lb == h' when feasible). Window order: sha256(state_key) ascending (fixed before any outcome). CPU cap stops
between windows. Warm-up on the cheapest window is discarded.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_types import Limits, Query  # noqa: E402

W = Path("/home/user/wt3/w4l_work")
OUT = ROOT / "docs/plans/w4_rank-data"
CAP = float(sys.argv[1]) if len(sys.argv) > 1 else 250.0
SEC = 0.5


def q_of(A, D, limit, r, budget):
    """(lower, upper, status) of Q for first write with result r; cap: only decide whether Q <= budget."""
    A2 = frozenset(A) | {r}
    D2 = frozenset(D) - A2
    k = budget - 1 - len(D2)
    if k < 0:
        return budget + 1, None, "BOUNDED"
    if not D2:
        return 1, 1, "EXACT"
    d = decide(Query(starts=A2, free=D2, goals=D2, limit=limit), k, Limits.seconds(SEC))
    if d.status == "feasible":
        return 1 + len(D2) + d.helper_lb, 1 + len(D2) + d.helper_lb, "EXACT"
    if d.status == "infeasible":
        return budget + 1, None, "BOUNDED"
    return 1 + len(D2) + max(0, d.helper_lb or 0), None, "UNKNOWN"


def main():
    states = {}
    for l in open(W / "j_states.jsonl"):
        s = json.loads(l)
        states[s["state_key"]] = s
    cands = [json.loads(l) for l in open(W / "j_candidates.jsonl")]
    assert hashlib.sha256((W / "j_states.jsonl").read_bytes()).hexdigest().startswith("1c7889ab")
    assert hashlib.sha256((W / "j_candidates.jsonl").read_bytes()).hexdigest().startswith("f44e9318")
    cands = [c for c in cands if c["split"] == "train"]
    cands.sort(key=lambda c: hashlib.sha256(c["state_key"].encode()).hexdigest())
    rows, ledger = [], []
    t_all = time.process_time()

    def label(c):
        s = states[c["state_key"]]
        A = [int(v) for v in s["registers"] if v is not None]
        D = [int(v) for v in s["local_goals"]]
        L = int(s["value_limit"])
        budget = int(s["budget"])
        out = []
        for a in c["actions"]:
            if set(a["plans"]) <= {"T"}:
                continue                                    # oracle-only candidate: never offered
            r = int(a["action"]["result"])
            lo, up, st = q_of(A, D, L, r, budget)
            out.append({"action_id": a["action"]["action_id"], "baseline": bool(a["baseline"]), "lower": lo, "upper": up, "status": st})
        return {"state_key": c["state_key"], "parent": c["parent"], "kind": c["kind"], "budget": budget, "n_demands": len(D), "cands": out}

    cheap = min(cands, key=lambda c: len(c["actions"]))
    c0 = time.process_time()
    label(cheap)                                            # warm-up, discarded
    ledger.append({"item": "warmup_discarded", "cpu": round(time.process_time() - c0, 3)})
    for c in cands:
        if time.process_time() - t_all > CAP:
            rows.append({"state_key": c["state_key"], "status": "not_run_cpu_cap"})
            continue
        c1 = time.process_time()
        r = label(c)
        r["cpu"] = round(time.process_time() - c1, 3)
        rows.append(r)
    tot = round(time.process_time() - t_all, 2)
    ledger.append({"item": "probe", "cpu": tot, "windows_labelled": sum(1 for r in rows if "cands" in r), "windows_total": len(rows)})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "practice_probe_rows.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    (OUT / "practice_probe_ledger.json").write_text(json.dumps(ledger, indent=1))
    print(ledger)


if __name__ == "__main__":
    main()
