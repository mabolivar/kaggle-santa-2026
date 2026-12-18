"""Practice probe: one chooser='student' episode with make_student on a practice parent (ledgered)."""
import argparse, json, sys
from santa import w5_contract as W, w5_loop as LP, w5_stubs as S, w5_learn as L, w5_learn_arms as A
from santa.io import load_puzzles

ap = argparse.ArgumentParser()
ap.add_argument("--parent", default="practice_0058")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--ckpt", default=None)
a = ap.parse_args()
pz = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}[a.parent]   # explicit path: never puzzles.csv
with A.LedgerRun("probe_student_episode", f"w5_learn_probe.py --parent {a.parent} --seed {a.seed}", planned=40):
    st = L.make_student(a.ckpt, seed=a.seed)
    states, recs = LP.run_episode(S.StubGenerator(), st, W.root_state(pz), {"menu_max": 8}, episode="probe")
kinds = [next(p["kind"] for p in r["menu"] if p["plan_id"] == r["chosen"]) for r in recs]
print(json.dumps({"parent": a.parent, "student": st.name, "decisions": len(recs), "nonbaseline": sum(k != "baseline" for k in kinds),
                  "menu_sizes": sorted(set(len(r["menu"]) for r in recs)), "writes": len(states[-1].prefix)}))
