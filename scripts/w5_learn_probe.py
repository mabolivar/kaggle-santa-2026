"""Practice G2 part 1: live student traces (fresh menus at every actual state) on fit parents, replayed with the allocator.
No teacher is called. Everything is ledgered. Usage: w5_learn_probe.py --parents practice_0038 ... --seed 3 --gen group"""
import argparse, json
from collections import Counter
from santa import w5_contract as W, w5_loop as LP, w5_stubs as S, w5_learn as L, w5_learn_arms as A
from santa.io import load_puzzles

ap = argparse.ArgumentParser()
ap.add_argument("--parents", nargs="+", default=["practice_0075", "practice_0158", "practice_0111"])
ap.add_argument("--seed", type=int, default=3)
ap.add_argument("--gen", default="group")
ap.add_argument("--out", default="docs/plans/w5_learn-data/probe_traces.jsonl")
a = ap.parse_args()
fit = json.load(open("docs/plans/w5_manifest.json"))["parents"]["dev_split"]["fit"]
assert all(p in fit for p in a.parents), "fit parents only"
P = {p.id: p for p in load_puzzles("data/practice_puzzles.csv")}     # explicit path: never puzzles.csv
if a.gen == "group":
    from santa.w5_generate import GroupGenerator as G
else:
    G = S.StubGenerator
gen = G()
st = L.make_student(seed=a.seed)
for pid in a.parents:
    pz, fail = P[pid], Counter()
    with A.LedgerRun("probe_live_trace", f"w5_learn_probe.py {pid} seed {a.seed} gen {a.gen}", planned=60):
        s, recs = W.root_state(pz), []
        try:
            states, recs = LP.run_episode(gen, st, s, {"menu_max": 8}, episode=f"probe:{pid}")
        except Exception as e:
            fail["generation_or_transition:" + type(e).__name__ + ":" + str(e)[:60]] += 1
        row = {"parent": pid, "gen": gen.name, "student": st.name, "decisions": len(recs), "fail": dict(fail)}
        if recs:
            kinds = [next(p["kind"] for p in r["menu"] if p["plan_id"] == r["chosen"]) for r in recs]
            row.update(nonbaseline=sum(k != "baseline" for k in kinds), menu_sizes=dict(Counter(len(r["menu"]) for r in recs)),
                       informative_menus=sum(len(r["menu"]) > 1 for r in recs), committed=len(states[-1].prefix))
            try:
                _, info = W.finish(pz, states[-1])
                row.update(replayed_len=info["replayed_len"], program_sha=info["program_sha"][:16])
            except Exception as e:
                row["fail"]["transition:finish:" + type(e).__name__] = 1
            with open(a.out, "a") as f:
                for r in recs:
                    f.write(W.dumps(r) + "\n")
    print(json.dumps(row))
