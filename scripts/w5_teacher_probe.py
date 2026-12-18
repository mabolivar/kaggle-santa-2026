"""Probe: label menus at baseline-trajectory states of a practice parent; appends to the T ledger."""
import json, sys, time, resource
resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))
from santa import w5_contract as W
from santa.w5_generate import GroupGenerator
from santa.w5_teacher import ProofTeacher
from santa.io import load_puzzles
pid, steps = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
g, T = GroupGenerator(), ProofTeacher()
s = W.root_state(P[pid]); t00 = time.process_time(); out = []
for step in range(max(steps) + 1):
    if step in steps:
        m = g.propose(s, {"menu_max": 8}); t0 = time.process_time()
        rows = T.label(s, m, {})
        cpu = time.process_time() - t0
        print(pid, "step", step, "vals", len(s.values), "rem", len(s.remaining), "label_cpu", round(cpu, 2))
        for p, r in zip(m, rows):
            print("  ", p.kind, len(p.writes), r["scope"], r["proof_status"], r["regret_lo"], r["regret_hi"], r["H_parent"] if "H_parent" in r else "", r["H_succ"] if "H_succ" in r else "", round(r["cpu"], 2))
        out.append({"step": step, "cpu": cpu, "statuses": [r["proof_status"] for r in rows]})
    s = W.apply(s, W.builder_step(s))
tot = time.process_time() - t00
open("docs/plans/w5_teacher-data/ledger.jsonl", "a").write(json.dumps({"run": "probe_" + pid, "steps": steps, "cpu_s": round(tot, 1), "label_cpu": round(sum(o["cpu"] for o in out), 1)}) + "\n")
