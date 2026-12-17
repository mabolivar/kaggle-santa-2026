# R3 results: exact window / plan teacher (`rank_plans`)

Branch `rank/r3-plans` (base R0 `f9855ad`, solver `27d340a`). Manifest hash `5748e84942a8603d`. Practice TRAIN puzzles only; nothing run on scored puzzles.

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 scripts/rank_plans.py smoke
python3 -m pytest tests/test_rank_plans.py
# labeling (chunked <=840 CPU-s, resumable; bench lane):
flock /home/user/wt2/bench3.lock taskset -c 3 python3 scripts/rank_plans.py pilot --manifest /home/user/wt2/rank_manifest.json \
  --states /home/user/wt2/exchange/r0_states.jsonl --out submissions/rank_plans --positions 0,1,2,3 --cpu-chunk 840 --cpu-total 1800
python3 scripts/rank_plans.py backfill --out submissions/rank_plans     # phi via the online candidates()
python3 scripts/rank_plans.py analyze  --out submissions/rank_plans
python3 scripts/rank_plans.py publish  --out submissions/rank_plans --exchange /home/user/wt2/exchange
```
## Design
At each sampled anchor-trajectory state the U7 window is rebuilt (first target + next two by price, nalt=8, one frozen pool). Each alternative of the first target is pinned (other plans of that goal removed before option pruning), the other lists are unchanged, prefixes off, node cap 200k; cost = distinct new values in the union. Free optimum (U7 direct) is solved too. Selected forks commit only the first plan's definitions (`forced={"defs": ...}`) and finish with the **anchor continuation `anchor_nalt1`** (K=128, nalt=1). Fork set per state (max 4): slot 0 (anchor, shared with the anchor trajectory), U7's pick, fewest immediate writes, then by forced cost. Lengths: verified physical (`program_of` + `check_program`) and virtual (`len(pool.defs)`).

## Data / hashes
- Rows: `/home/user/wt2/exchange/rank_plans_rows_v1.jsonl`, sha256 `6e6fbc86d2cc75f03c5185d1d6013cc811006eae35e2094b57c2e884897fe2b8` (copy gz in `rank_plans-data/`, sidecar `.sha256`). 1415 rows: 687 `fixed_lists/window_writes/optimal`, 364 `rollout/physical_len/observed`, 364 `rollout/virtual_len/observed`. `iteration=0`, `policy="u7"`, `continuation` = `window3_pin_first` (window rows) / `anchor_nalt1` (rollouts).
- Features sidecar `rank_plans_features_v1.json`; `base` = slot index (argmin = anchor). Feature names: imm_writes, slot, helpers_outside_targets, n_cands, price_c, n_remaining, n_defs, shared_with_other_window_lists, targets_written, imm_minus_min_imm, anchor_imm_writes, bitlen_first_target, window_size. Online API `rank_plans.candidates(dec)`; test checks phi equals row features and argmin(base) reproduces the anchor program definition for definition.
- Per-state summaries, analysis, phi in `rank_plans-data/`.

## Coverage and CPU
93 of 96 sampled states on all 24 TRAIN puzzles (3 states of practice_0106 missing at the cap; 1 state had a single candidate; 92 multi-candidate states, mean 7.5 candidates). 687 pinned solves + 92 free solves, **all exhaustive** (max 73 nodes), so bounded/timeout paths are covered by synthetic tests only.
Labeling CPU 1698.8 s (cap 1800; the "1931.8 s" in a log line double-counts anchor builds): anchor builds + forks 1457 s (mean 5.4 s per non-anchor fork), window generation 6.0 s, all 687 forced solves 0.19 s, U7-direct free solves 0.05 s. Separate, not labeling: 241 s feature backfill (dev cores). Online cost of `candidates()` is the ~6 s window generation per 92 states (about 0.065 s/state). Pricing is essentially free relative to forks; the cost is in completing programs.

## Results (denominators: 92 multi-candidate states, 24 puzzles; paired lengths, Δ = a − b, negative = a shorter)
| comparison | states W/T/L | puzzles W/T/L | ΣΔ | per-puzzle mean [boot95] | largest win | after dropping it |
|---|---|---|---|---|---|---|
| U7 pick vs anchor (physical) | 1/91/0 | 1/23/0 | −1 | −0.014 [−0.042, 0] | 0135: −1 | 0 |
| forced-cost argmin vs anchor | 1/91/0 | 1/23/0 | −1 | same | 0135: −1 | 0 |
| immediate-writes argmin vs anchor | 1/91/0 | 1/23/0 | −1 | same | 0135: −1 | 0 |
| forced-cost argmin vs U7 pick | 0/92/0 | 0/24/0 | 0 | 0 | | |
| virtual (U7 / forced vs anchor) | 1/91/0 | | −1 | | | |
| hindsight best of forks vs anchor (UPPER ESTIMATE) | 43/49/0 | 19/5/0 | −102 | −1.07 [−1.49, −0.69] | 0058: −14 | −88 |
| hindsight best vs U7 pick ("beyond U7", one-step) | 42/50/0 | 19/5/0 | −101 | | | |

No loss in the predeclared rules (they almost never leave the anchor). Largest loss: none (0).
Disagreement/ties: U7's action differs from the anchor in only 2/92 states; forced-cost argmin differs in 2; forced cost has spread in 88 states and its minimum is tied in 53. Forced cost is strictly below the anchor's in only 2 of 272 non-anchor forks.
Local vs completed order: 66 of 222 pairs (forced-cost strictly different and physical lengths different) reverse (30%); Pearson(forced-cost Δ, physical Δ) = 0.08, immediate-writes 0.07. Non-anchor forks overall: mean +1.42 physical (72 shorter, 58 equal, 142 worse) – a random alternative is worse than the anchor. Virtual = physical for 95.6% of forks, so allocation overhead is minor here.

## Correctness
Forced costs equal an independent Cartesian reference on 14 random fixtures; min forced = free optimum on all of them and on all 92 real states (0 failures); every union witness replayed (writes = cost); equal-value recipes, an expensive-first-plan-enabling-sharing fixture (immediate 2<3, joint 5>4), a dominated option surviving pinning, and node-cap runs (status bounded, cost ≥ optimum ≥ lb, never "optimal") are tested. Anchor fork equals the anchor trajectory.

## Gate: DEFER (do not imitate U7 / R6 on this teacher)
Compared against the matched anchor control with identical continuation: the predeclared rules give 1 puzzle with a change (needs >=5) and 0 after dropping the largest. U7 direct is also cheaper (0.05 s vs 0.19 s for all forced prices). The 19-puzzle hindsight gain is a minimum over ~4 noisy forks of a chaotic continuation and cannot be a deployable rule; against the null (random non-anchor fork +1.42) it is a winner's-curse upper estimate. Labels are retained for richer windows / physically informed reranking only if they beat direct U7.

## Caveats and negatives
- Forks were chosen in forced-cost order (364/687 candidates), so correlation and reversal figures are conditional on that selection; the pilot is 93 states.
- "Beyond direct U7" is a one-step U7 action followed by the anchor continuation; a full `u7exact` continuation was not run.
- The old four-round DAgger heuristic was not compared: `dagger.lookahead` labels tree-node decisions on a `Machine` state of the policy planner, not split_beam plan choices, so the action sets do not coincide.
- Fixed-list optimality only (restricted-exact); says nothing about the unrestricted problem. Continuations are the anchor, not U7-exact.
- Conclusion: the exact local price almost always agrees with the anchor, and where alternatives exist, local savings do not predict completed length. We cannot conclude anything about full-U7 continuations or unrestricted plans.
