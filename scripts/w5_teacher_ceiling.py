"""Ceiling probe: how large a cap does the helper oracle need for single-target groups at late states?"""
import json, time, resource
resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))
from santa import w5_contract as W
from santa.w5_teacher import HSolver
from santa.io import load_puzzles
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
t00 = time.process_time(); res = []
for pid, back in (("practice_0058", 1), ("practice_0038", 2)):
    s = W.root_state(P[pid]); path = [s]
    while not s.done:
        s = W.apply(s, W.builder_step(s)); path.append(s)
    st = path[-1 - back]; _, prices = W.builder_options(st); t = prices[0][1]
    for cap in (5.0, 20.0):
        h = HSolver(); lo, hi, cpu, why = h.solve(st.values, [t], st.limit, cap, 8, 5_000_000)
        res.append({"parent": pid, "vals": len(st.values), "rem": len(st.remaining), "builder_cost": prices[0][0], "cap": cap, "H_lo": lo, "H_hi": hi, "cpu": round(cpu, 1), "why": why})
        print(res[-1], flush=True)
open("docs/plans/w5_teacher-data/ceiling.json", "w").write(json.dumps(res, indent=1))
open("docs/plans/w5_teacher-data/ledger.jsonl", "a").write(json.dumps({"run": "ceiling", "cpu_s": round(time.process_time() - t00, 1)}) + "\n")
