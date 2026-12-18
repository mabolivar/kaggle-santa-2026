"""Label saved student-trace states with T's ProofTeacher under the stratified rule frozen in w5_learn-results.md.
Strata by remaining targets: le3 (all states), 4to8 (every 4th), gt8 (every 8th). Rows -> labels_L.jsonl (ledgered)."""
import argparse, json
from collections import Counter, defaultdict
from santa import w5_contract as W, w5_learn as L, w5_learn_arms as A
from santa.w5_teacher import ProofTeacher
from santa.io import load_puzzles

ap = argparse.ArgumentParser()
ap.add_argument("--parents", nargs="+", required=True)
ap.add_argument("--traces", default="docs/plans/w5_learn-data/probe_traces.jsonl")
ap.add_argument("--out", default="docs/plans/w5_learn-data/labels_L.jsonl")
ap.add_argument("--max_cpu", type=float, default=400)
a = ap.parse_args()
fit = json.load(open("docs/plans/w5_manifest.json"))["parents"]["dev_split"]["fit"]
assert all(p in fit for p in a.parents)
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}
recs = defaultdict(list)
for l in open(a.traces):
    r = W.loads(l)
    if r["parent"] in a.parents:
        recs[r["parent"]].append(r)
T = ProofTeacher()
stat = Counter()
import time
t_start = time.process_time()
with A.LedgerRun("label_L_states", f"w5_learn_label.py {' '.join(a.parents)}", planned=a.max_cpu):
    for pid in a.parents:
        s = W.root_state(P[pid]); seen = Counter()
        for r in sorted(recs[pid], key=lambda r: int(r["step"])):
            rem = len(s.remaining)
            st = "le3" if rem <= 3 else ("4to8" if rem <= 8 else "gt8")
            seen[st] += 1
            take = st == "le3" or (st == "4to8" and (seen[st] - 1) % 4 == 0) or (st == "gt8" and (seen[st] - 1) % 8 == 0)
            plans = [W.make_plan([tuple(w) for w in p["writes"]], p["kind"], p["source"], p["covers"], p["meta"]) for p in r["menu"]]
            assert s.state_key == r["state_key"]
            if take and time.process_time() - t_start < a.max_cpu:
                stat[(st, "queried")] += 1
                try:
                    rows = T.label(s, plans, {"menu_max": 8})
                except Exception as e:
                    stat[(st, "proof_error")] += 1; stat[("err", type(e).__name__)] += 1
                    continue
                ex, stage = L.make_example(s, plans, rows, source="student")
                cert = ex is not None
                stat[(st, "certified_menu" if cert else "uncertified_menu")] += 1
                stat[(st, "rows_" + "/".join(sorted({x["proof_status"] for x in rows})))] += 1
                if cert and not ex["opt"].all(): stat[(st, "informative")] += 1
                with open(a.out, "a") as f:
                    for x in rows:
                        f.write(W.dumps({**x, "parent": pid, "stratum": st, "step": r["step"]}) + "\n")
            s = W.apply(s, next(p for p in plans if p.plan_id == r["chosen"]))
for k, v in sorted(stat.items(), key=str): print(k, v)
