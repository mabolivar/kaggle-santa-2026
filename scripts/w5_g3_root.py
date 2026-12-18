"""G3 (addendum B): root lookahead R0 vs matched builder restarts on dev_eval parents, frozen order, stop at cap.

Writes docs/plans/w5_g3/rows.jsonl and programs.jsonl (every program replayed with check_program).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa import split_beam as SB  # noqa: E402
from santa import w5_contract as W  # noqa: E402
from santa.io import load_puzzles  # noqa: E402
from santa.rank_schedule import schedule_squeeze  # noqa: E402
from santa.verify import check_program  # noqa: E402
from santa.w5_generate import GroupGenerator  # noqa: E402

CAP = 1020.0
LEDGER = ROOT / "docs/plans/w5_integration-data/ledger.jsonl"
OUT = ROOT / "docs/plans/w5_g3"


def ledger_total():
    return sum(json.loads(l)["cpu_s"] for l in LEDGER.read_text().splitlines() if l.strip())


def sha(prog):
    return hashlib.sha256(json.dumps([list(i) for i in prog], separators=(",", ":")).encode()).hexdigest()


def r0(p):
    t0 = time.process_time()
    s = W.root_state(p)
    menu = GroupGenerator().propose(s, {"menu_max": 8})
    comp = W.Completion()
    rows = []
    for plan in menu:
        W.check_plan(s, plan)
        end = comp.complete(W.apply(s, plan))
        prog, rec = W.finish(p, end)
        rows.append((rec["replayed_len"], plan.kind, plan.plan_id, prog))
    best = min(rows, key=lambda x: (x[0], x[1] != "baseline"))
    return best, rows, time.process_time() - t0


def restart(p, seed):
    t0 = time.process_time()
    pool = SB.construct(p, K=128) if seed is None else SB.construct(p, K=128, seed=seed)
    prog = schedule_squeeze(p, pool.defs, pool.pos)
    n = check_program(p, prog)
    return n, prog, time.process_time() - t0


def main():
    man = json.load(open(ROOT / "docs/plans/w5_manifest.json"))
    order = [i for i in man["parents"]["order"] if i in man["parents"]["dev_split"]["dev_eval"]]
    P = {x.id: x for x in load_puzzles(ROOT / "data/practice_puzzles.csv")}
    OUT.mkdir(parents=True, exist_ok=True)
    r0_cpus = []
    for pid in order:
        proj = 2.2 * (sum(r0_cpus) / len(r0_cpus)) if r0_cpus else 120.0
        if ledger_total() + proj > CAP:
            print(f"stop before {pid}: ledger {ledger_total():.1f} + projected {proj:.1f} > {CAP}")
            break
        p = P[pid]
        inc = man["parents"]["incumbent"]["per_parent"][pid]
        t_all = time.process_time()
        (blen, bkind, bid, bprog), rows, c_r0 = r0(p)
        r0_cpus.append(c_r0)
        n_alt = len(rows) - 1
        ctrl, c_ctrl, j = [], 0.0, 0
        while c_ctrl < c_r0 or j == 0:
            n, prog, c = restart(p, None if j == 0 else j)
            ctrl.append((n, j, prog, c))
            c_ctrl += c
            j += 1
        while len(ctrl) < 1 + n_alt:                          # equal-count control (reported separately)
            n, prog, c = restart(p, len(ctrl))
            ctrl.append((n, len(ctrl), prog, c))
        cpu_ctrl_matched = 0.0
        matched = []
        for n, jj, prog, c in ctrl:
            if cpu_ctrl_matched >= c_r0 and jj > 0:
                break
            matched.append((n, jj, prog))
            cpu_ctrl_matched += c
        m_best = min(matched, key=lambda x: (x[0], x[1]))
        eq_best = min(ctrl[: 1 + n_alt], key=lambda x: (x[0], x[1]))
        det = ctrl[0]
        row = {"parent": pid, "incumbent": inc["len"], "r0_len": blen, "r0_plan_kind": bkind, "r0_plan_id": bid,
               "r0_cpu": round(c_r0, 2), "menu_lens": sorted([(r[0], r[1]) for r in rows]),
               "matched_len": m_best[0], "matched_restarts": len(matched), "matched_cpu": round(cpu_ctrl_matched, 2),
               "equal_count_len": eq_best[0], "equal_count_restarts": 1 + n_alt,
               "restart_lens": [c[0] for c in ctrl],
               "det_restart_is_incumbent": det[0] == inc["len"] and sha(det[2]) == inc["program_sha"], "r0_sha": sha(bprog), "matched_sha": sha(m_best[2]),
               "total_cpu": round(time.process_time() - t_all, 2)}
        print(json.dumps(row), flush=True)
        with open(OUT / "rows.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")
        with open(OUT / "programs.jsonl", "a") as f:
            f.write(json.dumps({"parent": pid, "arm": "R0", "len": blen, "sha": sha(bprog),
                                "program": [list(i) for i in bprog]}) + "\n")
            f.write(json.dumps({"parent": pid, "arm": "matched_restarts", "len": m_best[0], "seed_index": m_best[1],
                                "sha": sha(m_best[2]), "program": [list(i) for i in m_best[2]]}) + "\n")
        with open(LEDGER, "a") as f:
            f.write(json.dumps({"item": f"G3 {pid}: R0 + matched and equal-count restarts", "cpu_s": row["total_cpu"],
                                "basis": "process CPU"}) + "\n")


if __name__ == "__main__":
    main()
