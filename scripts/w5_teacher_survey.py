"""Survey: student trajectory (StubStudent, GroupGenerator), then at sampled states a forced_stress correction
(plumbing only) with ProofTeacher labels at the pre-decision state and the actual successor, rewind and branch
completion via w5_loop.correct. Ledgers CPU. Usage: w5_teacher_survey.py <parent> <step,step,...>"""
import json, sys, time, resource
resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))
from santa import w5_contract as W, w5_loop as LP
from santa.w5_generate import GroupGenerator
from santa.w5_stubs import StubStudent
from santa.w5_teacher import ProofTeacher
from santa.io import load_puzzles
pid, steps = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
man = json.load(open("docs/plans/w5_manifest.json"))
base_len = man["parents"]["incumbent"]["per_parent"][pid]["len"]
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
puz = P[pid]; gen, stu, T = GroupGenerator(), StubStudent(), ProofTeacher()
caps = {"menu_max": 8}
t00 = time.process_time()
states, recs = LP.run_episode(gen, stu, W.root_state(puz), caps, episode="t_survey", trajectory="student_ordinary")
print(pid, "student trajectory", len(recs), "decisions; nonbaseline chosen:",
      sum(1 for r in recs if next(p for p in r["menu"] if p["plan_id"] == r["chosen"])["kind"] != "baseline"), flush=True)
out = open(f"docs/plans/w5_teacher-data/survey_{pid}.jsonl", "a")
for st in steps:
    if st >= len(states) - 1:
        continue
    pre = states[st]; t0 = time.process_time()
    menu = LP.checked_menu(gen, pre, caps)
    alts = [p for p in menu if p.kind != "baseline"]
    if not alts:
        print(" step", st, "no nonbaseline plan"); continue
    chosen = alts[0]
    res = LP.correct(puz, gen, stu, T, pre, chosen, caps, episode="t_survey", continuation="student", baseline_len=base_len)
    cpu = time.process_time() - t0
    prog = {r["trajectory"]: r["replayed_len"] for r in res["programs"]}
    summ = {"parent": pid, "step": st, "chooser": "forced_stress", "rem": len(pre.remaining), "cpu": round(cpu, 1),
            "pre_status": [r["proof_status"] for r in res["labels_pre"]],
            "succ_status": [r["proof_status"] for r in res["labels_succ"]],
            "scopes_pre": [r["scope"] for r in res["labels_pre"]],
            "bounds_pre": [[r["regret_lo"], r["regret_hi"]] for r in res["labels_pre"]],
            "expert": res["expert"], "student_choice": res["student_choice"], "programs": prog, "baseline_len": base_len,
            "rewound_to": res["rewound_to"]}
    out.write(json.dumps(summ) + "\n"); out.flush()
    for r in res["labels_pre"] + res["labels_succ"]:
        out.write(W.dumps(r) + "\n")
    print(" step", st, json.dumps({k: summ[k] for k in ("rem", "cpu", "pre_status", "succ_status", "programs")}), flush=True)
tot = time.process_time() - t00
open("docs/plans/w5_teacher-data/ledger.jsonl", "a").write(json.dumps({"run": "survey_" + pid, "steps": steps, "cpu_s": round(tot, 1)}) + "\n")
print("cpu", round(tot, 1))
