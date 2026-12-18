"""Label-only coverage at actual student states (StubStudent + GroupGenerator trajectory). Usage: parent stride [maxn]"""
import json, sys, time, resource
resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))
from santa import w5_contract as W, w5_loop as LP
from santa.w5_generate import GroupGenerator
from santa.w5_stubs import StubStudent
from santa.w5_teacher import ProofTeacher
from santa.io import load_puzzles
pid, stride, maxn = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
puz = P[pid]; gen, stu, T = GroupGenerator(), StubStudent(), ProofTeacher()
caps = {"menu_max": 8}; t00 = time.process_time()
states, recs = LP.run_episode(gen, stu, W.root_state(puz), caps, episode="t_cov", trajectory="student_ordinary")
n = len(states) - 1
idx = sorted(set(list(range(0, n, stride)) + [n - 3, n - 2, n - 1]))[-maxn:] if maxn else list(range(0, n, stride))
idx = [i for i in idx if 0 <= i < n]
out = open(f"docs/plans/w5_teacher-data/coverage_{pid}.jsonl", "w")
for i in idx:
    s = states[i]; menu = LP.checked_menu(gen, s, caps); t0 = time.process_time()
    rows = T.label(s, menu, {})
    chosen = recs[i]["chosen"]
    out.write(json.dumps({"parent": pid, "step": i, "rem": len(s.remaining), "n_steps": n, "chosen": chosen,
                          "label_cpu": round(time.process_time() - t0, 2), "rows": [
        {"plan_id": r["plan_id"], "kind": r["plan_kind"], "k": r["k"], "scope": r["scope"], "status": r["proof_status"],
         "lo": r["regret_lo"], "hi": r["regret_hi"], "h_full": r["h_full"]} for r in rows]}) + "\n"); out.flush()
    print(pid, i, "rem", len(s.remaining), [r["proof_status"][:2] for r in rows], round(time.process_time() - t0, 1), flush=True)
tot = time.process_time() - t00
open("docs/plans/w5_teacher-data/ledger.jsonl", "a").write(json.dumps({"run": "coverage_" + pid, "states": idx, "cpu_s": round(tot, 1)}) + "\n")
