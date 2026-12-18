"""G comparison on fit parents: unchanged vs independent vs joint over the same GroupGenerator pool."""
import json, sys, time
from pathlib import Path
from santa import w5_contract as W, w5_loop as LP, w5_generate as G
from santa.io import load_puzzles

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/plans/w5_generate-data/ledger.jsonl"
OUT = ROOT / "docs/plans/w5_generate-data/compare.jsonl"
CAPS = {"menu_max": 8}
P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
MAN = json.load(open(ROOT / "docs/plans/w5_manifest.json"))


def reuse(state):
    """plan-created non-target intermediates later used as operands by a different plan; also per-plan counts."""
    tg = set(state.targets)
    bounds = [0] + list(state.commits)
    owner = {}
    for k in range(len(state.commits)):
        for w in state.prefix[bounds[k]:bounds[k + 1]]:
            owner[w[3]] = k
    used = 0
    seen = set()
    for k in range(len(state.commits)):
        for w in state.prefix[bounds[k]:bounds[k + 1]]:
            for x in (w[1], w[2]):
                if x in owner and owner[x] != k and x not in tg and x not in seen:
                    seen.add(x); used += 1
    return used


def arm(pid, name, chooser, gen):
    puzzle = P[pid]
    root = W.root_state(puzzle)
    t0 = time.process_time()
    rec = {"parent": pid, "arm": name, "stage": None}
    try:
        stage = "generation/transition"
        states, recs = LP.run_episode(gen, chooser, root, CAPS, episode=f"{pid}-{name}", chooser="student")
        stage = "finish"
        end = states[-1]
        _, info = W.finish(puzzle, end)
        menus = [len(r["menu"]) for r in recs]
        nb = sum(1 for r in recs if len(r["menu"]) > 1)
        chosen_nb = sum(1 for r in recs if next(m for m in r["menu"] if m["plan_id"] == r["chosen"])["kind"] != "baseline")
        rec.update(committed=info["committed_writes"], replayed=info["replayed_len"], reuse=reuse(end),
                   steps=len(recs), menu_mean=round(sum(menus) / len(menus), 2), frac_nonbaseline_menu=round(nb / len(recs), 3),
                   nonbaseline_chosen=chosen_nb, sha=info["program_sha"], stage="ok")
    except Exception as e:
        rec.update(stage=stage, error=repr(e)[:300])
    rec["cpu"] = round(time.process_time() - t0, 2)
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    with open(LEDGER, "a") as f:
        f.write(json.dumps({"script": "w5_generate_compare", "parent": pid, "arm": name, "cpu": rec["cpu"], "stage": rec["stage"]}) + "\n")
    print(rec, flush=True)


if __name__ == "__main__":
    pid = sys.argv[1]
    arms = sys.argv[2].split(",")
    gen = G.GroupGenerator()
    ch = {"unchanged": G.UnchangedBuilder(), "independent": G.IndependentChooser(), "joint": G.JointChooser()}
    for a in arms:
        arm(pid, a, ch[a], gen)
    with open(ROOT / "docs/plans/w5_generate-data/gen_stats.jsonl", "a") as f:
        f.write(json.dumps({"parent": pid, "stats": gen.stats}) + "\n")
