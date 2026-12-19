"""Independent CG sweep on practice_0030 (owner comment 7874889145): control only, never the witness.

Overlapping windows (starts every 3 positions, lengths 12/20/30/40, 1..12 obligations), adaptive
cover-LP pricing with Pulse (decide) blocks, limits lifted: K_HELPERS=3, 400 oracle calls per
window, 0.25 s per call. Worker w takes windows with index % 4 == w. Stops at the first verified
program <= 112 (any worker), at the deadline, or on an integrity failure.
  python3 scripts/d0030_sweep.py <worker> <out_dir> <deadline_epoch>
"""
import hashlib, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from santa import cg1_cover as cg
from santa.io import load_puzzles
from santa.verify import check_program

w_idx, out, deadline = int(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
cg.K_HELPERS, cg.BUDGET, cg.CALL_S, cg.N_PROPOSALS = 3, 400, 0.25, 16
if len(sys.argv) > 5:                       # deepening pass: longer calls, same windows
    cg.CALL_S, cg.BUDGET = float(sys.argv[4]), int(sys.argv[5])
p = {q.id: q for q in load_puzzles(ROOT / "data/practice_puzzles.csv")}["practice_0030"]
rows = [json.loads(l) for l in open(ROOT / "docs/plans/fwd_pulse/cg1/screen_run/results.jsonl")]
C = [tuple(i) for i in next(r for r in rows if r["id"] == "practice_0030" and r["arm"] == "fixed")["program"]]
assert check_program(p, C) == 113
states = cg._states(p, C)
live = cg._live(C, p.registers)
prod = {}
for k in range(len(C)):
    prod.setdefault(states[k + 1][C[k][3]], []).append(k)
wins = []
for s in range(0, len(C), 3):
    for L in (12, 20, 30, 40):
        e = min(len(C), s + L)
        n = cg.count_obl(p, C, states, live, prod, s, e)
        if 1 <= n <= 12 and (s, e) not in wins:
            wins.append((s, e))
mine = [x for k, x in enumerate(wins) if k % 4 == w_idx]
tag = "" if len(sys.argv) <= 5 else f"_d{sys.argv[4]}"
log = open(out / f"w{w_idx}{tag}.jsonl", "a")
for s, e in mine:
    if time.time() > deadline or (out / "STOP").exists():
        break
    w = cg.analyse(p, C, states, live, prod, s, e)
    st = {k: 0 for k in ("oracle_calls", "alloc_or_sim_fail", "feasible_cone", "feasible_oracle",
                         "proposals", "lp_solves", "priced_out", "masks_evaluated", "feasible_masks")}
    t0 = time.process_time()
    ins = cg.solve_window(p, C, states, w, "adaptive", time.process_time() + max(1.0, min(120.0, deadline - time.time())), st)
    rec = dict(s=s, e=e, H=w.H, n=w.n, cpu=round(time.process_time() - t0, 2), found=ins is not None,
               new_len=None if ins is None else len(ins), **st)
    if ins is not None:
        new = C[:s] + [tuple(x) for x in ins] + C[e:]
        L2 = check_program(p, new)
        rec["replayed"] = L2
        rec["sha"] = hashlib.sha256(json.dumps([list(i) for i in new], separators=(",", ":")).encode()).hexdigest()
        if L2 <= 112:
            (out / f"solution_w{w_idx}.json").write_text(json.dumps(dict(program=[list(i) for i in new], **rec)))
            (out / "STOP").write_text(str(w_idx))
    log.write(json.dumps(rec) + "\n"); log.flush()
    if rec.get("replayed", 999) <= 112:
        break
print("done", w_idx, len(mine))
