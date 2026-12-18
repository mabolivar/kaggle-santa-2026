"""Frozen control for the hindsight table: at each sampled state, best of N seeded builder restarts (N = number of
menu alternatives; split_beam.construct(seed=s), s=0..N-1) from the SAME state, plus replayable programs for the best
alternative and the best restart. Restarts run on a pseudo-puzzle whose starts are the state's values (all held values
stay in the working set; no recency window): disclosed deviation from Completion. Order of states: priority list, stops at cap."""
import json, sys, time
from pathlib import Path
from santa import w5_contract as W, w5_generate as G
from santa.io import Puzzle, load_puzzles
from santa.split_beam import construct

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/plans/w5_generate-data"
P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}
H = [json.loads(l) for l in open(D / "hindsight.jsonl")]


def restart(state, puzzle, seed):
    pp = Puzzle(id=state.parent, starting_values=tuple(sorted(state.values)), targets=state.remaining,
                value_limit=state.limit)
    pool = construct(pp, 128, seed=seed)
    ws = sorted(pool.defs, key=lambda v: pool.pos[v])
    plan = W.make_plan([(pool.defs[v][0], pool.defs[v][1], pool.defs[v][2], v) for v in ws], "stress", "restart")
    end = W.apply(state, plan)
    prog, rec = W.finish(puzzle, end)
    return prog, rec


def main(cap):
    t0 = time.process_time()
    gen = G.GroupGenerator()
    comp = W.Completion()
    prio = {"practice_0058": 0, "practice_0106": 1, "practice_0038": 2}
    keys = sorted({(r["parent"], r["step"]) for r in H}, key=lambda k: (prio[k[0]], k[1]))
    # trajectories (baseline path) are cheap and memoised
    states = {}
    for pid in prio:
        s = W.root_state(P[pid]); i = 0
        while not s.done:
            states[(pid, i)] = s
            s = W.apply(s, W.builder_step(s)); i += 1
    for k in keys:
        if time.process_time() - t0 > cap:
            print("stopped before", k, flush=True)
            break
        pid, step = k
        puzzle, s = P[pid], states[k]
        rows = [r for r in H if (r["parent"], r["step"]) == k]
        alts = [r for r in rows if r["kind"] != "baseline"]
        base = rows[0]["baseline_replayed"]
        bestalt = min(alts, key=lambda r: (r["replayed"], r["plan_id"]))
        menu = {p.plan_id: p for p in gen.propose(s, {"menu_max": 8})}
        endalt = comp.complete(W.apply(s, menu[bestalt["plan_id"]]))
        paltprog, altrec = W.finish(puzzle, endalt)
        best = None
        for seed in range(len(alts)):
            prog, rec = restart(s, puzzle, seed)
            if best is None or rec["replayed_len"] < best[1]["replayed_len"]:
                best = (prog, rec, seed)
        out = {"parent": pid, "step": step, "N": len(alts), "baseline": base, "alt_best": altrec["replayed_len"],
               "alt_best_plan": bestalt["plan_id"], "alt_best_relation": bestalt["relation"],
               "alt_best_sha": altrec["program_sha"], "restart_best": best[1]["replayed_len"],
               "restart_best_seed": best[2], "restart_best_sha": best[1]["program_sha"],
               "cpu_cum": round(time.process_time() - t0, 1)}
        with open(D / "restarts.jsonl", "a") as f:
            f.write(json.dumps(out) + "\n")
        with open(D / "programs.jsonl", "a") as f:
            f.write(json.dumps({"parent": pid, "step": step, "kind": "alt_best", "sha": altrec["program_sha"],
                                "prefix": [list(w) for w in s.prefix], "plan": [list(w) for w in menu[bestalt["plan_id"]].writes],
                                "program": [list(i) for i in paltprog]}) + "\n")
            f.write(json.dumps({"parent": pid, "step": step, "kind": "restart_best", "seed": best[2],
                                "sha": best[1]["program_sha"], "prefix": [list(w) for w in s.prefix],
                                "program": [list(i) for i in best[0]]}) + "\n")
        print(out, flush=True)
    with open(D / "ledger.jsonl", "a") as f:
        f.write(json.dumps({"script": "w5_generate_restarts", "cpu": round(time.process_time() - t0, 1)}) + "\n")


if __name__ == "__main__":
    main(float(sys.argv[1]))
