"""Hindsight best-of-menu headroom (NOT deployable): sampled states on the unchanged trajectory (every 4th state
from step 0); every menu plan rolled out with the builder completion and replayed (finish). Scope rollout,
NOT_A_PROOF. Stops at the CPU cap with partial coverage."""
import json, sys, time
from pathlib import Path
from santa import w5_contract as W, w5_generate as G
from santa.io import load_puzzles

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/plans/w5_generate-data"
CAPS = {"menu_max": 8}
P = {p.id: p for p in load_puzzles(ROOT / "data/practice_puzzles.csv")}


def main(pid, cap):
    puzzle = P[pid]
    gen, comp = G.GroupGenerator(), W.Completion()
    s, step, t0 = W.root_state(puzzle), 0, time.process_time()
    status = "complete"
    while not s.done:
        if step % 4 == 0:
            if time.process_time() - t0 > cap:
                status = f"stopped at step {step} (cap {cap} CPU-s)"
                break
            menu = gen.propose(s, CAPS)
            rows = []
            for p in menu:
                succ = W.apply(s, p)
                end = comp.complete(succ)
                _, rec = W.finish(puzzle, end)
                rows.append((p, rec["replayed_len"]))
            base_len = next(l for p, l in rows if p.kind == "baseline")
            with open(D / "hindsight.jsonl", "a") as f:
                for p, l in rows:
                    f.write(json.dumps({"parent": pid, "step": step, "remaining": len(s.remaining), "kind": p.kind,
                        "relation": G.meta_of(p).get("relation"), "writes": len(p.writes), "plan_id": p.plan_id,
                        "replayed": l, "baseline_replayed": base_len, "delta": l - base_len,
                        "scope": "rollout", "proof_status": "NOT_A_PROOF"}) + "\n")
        s = W.apply(s, W.builder_step(s))
        step += 1
    cpu = round(time.process_time() - t0, 1)
    with open(D / "ledger.jsonl", "a") as f:
        f.write(json.dumps({"script": "w5_generate_hindsight", "parent": pid, "cpu": cpu, "status": status}) + "\n")
    print(pid, cpu, status, flush=True)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
