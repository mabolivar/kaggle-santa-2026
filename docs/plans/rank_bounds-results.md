# R2 rank_bounds: certified preferences from incomplete exact searches (bounded feasibility study)

Branch `rank/r2-bounds` (base R0 `f9855ad`). Manifest hash `5748e84942a8603d`. Gate: **STOP / defer** (no actionable disagreement).

## What was measured
For sampled decision states (anchor trajectory, K=128, pilot TRAIN puzzles only) the forced actions are the U7 alternatives for the
chosen target t (nalt=8, slot 0 = anchor). Objective: relaxed window writes, unlimited retention. S = starts u all defs, obligations D =
t plus the 1 (w2) or 2 (w3) next-cheapest targets, value limit L. Per action: replay the definitions, count c once, D' = D - S'.
LB = c + |D'| + helper_lb (`helper_pulse.decide`, k=0,1,2 round-robin, 3000 nodes per call; only budgets fully excluded count).
UB = c + writes of a replayed continuation (decide witness or greedy `plan_target` replay), re-checked with `replay_recipes`.
An interrupted search contributes only its last fully excluded budget; it never gives a UB or a negative label.
A window is refined only while some pair involving it is open. Cardinality-only baseline: LB0 = c + |D'| with the same UBs.
Certified pairs counted from the emitted rows through `rank_manifest.strict_preference` and asserted equal to the bound objects.
Rows: task `proof`, teacher R2, scope `unrestricted_relaxed`, units `window_writes`, continuation `relaxed_window_obligations:w<n>:<hash of D>`.
Relaxed labels: need physical validation before any training.

## Correctness
* `tests/test_rank_bounds.py` (11 tests) and `scripts/rank_bounds.py smoke`: random tiny instances (starts, limits 24/36/48, 2-3 goals, 1-2 step
  actions), node caps 1/50/3000, shared decide caches across different starts/limits. Every action checked `LB <= BFS optimum <= UB`;
  every strict pair checked opt_i < opt_j; certified ties opt_i == opt_j. Smoke: 810 pairs, 329 strict, 290 ties, 191 open,
  **0 false certificates**, 0 skipped. Handwritten: multi-goal action (writes counted once), tie, changed starts/limits, timeout (cap 1),
  [35,39] vs [42,45] prefers, [35,39] vs [37,41] abstains, touching intervals abstain, unknown row needs `lb_source`.
* Real states: every UB witness replay-verified; `lb <= ub` assertion never fired. Real instances cannot be BFS-checked (values up to 1e18).

## Pilot results (CPU-capped: 13 of 24 TRAIN puzzles, smallest D first; 52 states x 8 candidate actions max; 389 actions)
Not covered: the 11 largest puzzles (0135, 0188, 0075, 0155, 0120, 0158, 0091, 0059, 0143, 0180, 0048) - cap reached.

| window | states | puzzles | states with strict pair | puzzles | strict pairs | cardinality-only pairs | extra pairs | states with extra | anchor disagreements |
|---|---|---|---|---|---|---|---|---|---|
| w2 | 52 | 13 | 10 | 5 | 112 | 17 | 95 | 9 | **0** |
| w3 | 52 | 13 | 1 | 1 | 17 | 17 | 0 | 0 | **0** |

* Every certified pair favours the anchor (anchor strictly beats an alternative in 10 w2 states, 1 w3 state); no alternative ever
  certified better than the anchor. Disagreements: 0 states, 0 puzzles. The gate needs >= 5 puzzles with an actionable change.
* Pairs certified while both actions were only bounded (before either optimum known): w2 17 pairs in 5 states (4 puzzles); w3 0.
  Most extra certificates come from actions that are already optimal (|D'| = 1 after the action, so `decide` finishes).
* Statuses in rows: 724 bounded, 54 optimal; UB source: 747 greedy replay, 16 no obligations, 15 decide witness.
* CPU: snapshot replay + bounds 797 s total (bounds 687 s, replay 110 s), w2 bounds 279 s, w3 407 s. CPU of states with an extra
  certificate: 10.7 s over 9 states (~1.2 s per additional informative state); w3 spent 407 s for zero extra certificates.
* Full enumeration comparison (`fullcmp`, run untimed on dev cores because the bench lanes were busy; k<=4, 100k nodes per call) on the
  5 w2 states with both-bounded pairs: all-optimal reached in 3 of 5 states, costing 0.9, 3.9 and 3.0 s versus 0.12, 0.43, 2.44 s at stop
  (1.2x-9x more); in the other 2 states (0023, 0106) full enumeration was not completed (63 s and 20 s, 2/8 and 7/8 actions optimal). So
  early stopping is cheaper than full enumeration here, but it only ever confirms the anchor.

## Gate decision: STOP (no teacher route)
Compared against the anchor (an information-only practical limit): zero real-state disagreements with the anchor, so there is nothing
to feed R6; extra certificates exist but are concentrated in small w2 windows where one obligation remains, and w3 (the actual U7 window size)
yields nothing beyond cardinality. A pass would need >= 5 puzzles with an actionable change and positive savings after dropping the largest.

## Cannot conclude
Nothing about larger puzzles (11 not run), about k > 2 or bigger node allowances, or about physical lengths (relaxed scope). The loose
greedy UB (gaps of 2-5 writes on w3) is the binding limit, not LB strength. No features/`base` vectors were produced for R6 (not cheap and
no actionable labels).

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 -m pytest -q tests/test_rank_bounds.py ; python3 scripts/rank_bounds.py smoke
flock -n /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_bounds.py pilot --out submissions/rank_bounds --max-cpu 780
python3 scripts/rank_bounds.py fullcmp --out submissions/rank_bounds
```
Data: `docs/plans/rank_bounds-data/`; rows also at `/home/user/wt2/exchange/rank_bounds_rows_v1.jsonl` (sha256
b6524f41fbab4a2898a04245c22b7d5eddd8a5b2d8846d9a63e284c36100bc61); states_summary sha256 d16c8735cfc93c7399d7533b99678fac492d4150f138d0b566c37de6f388ba95.
