# R6 ranking infrastructure (`rank_fit`): phase 1 report

Branch `rank/r6-fit` (base R0 f9855ad). Manifest hash `5748e84942a8603d`. Phase 1 only: reader, pair construction,
fitting code, evaluation harness and synthetic tests. **No real teacher labels were used or fitted.** No gate
decision is made here (the gate applies to teachers R2-R5, not to R6 infrastructure).

## Files
- `src/santa/rank_fit.py`, `scripts/rank_fit.py`, `tests/test_rank_fit.py`
- new weights/results go only to `docs/plans/rank_fit-data/` (never `src/santa/dagger_weights.json`)

## API (src/santa/rank_fit.py)
- `check_rows(rows, manifest)`: refuses a manifest-hash mismatch, a puzzle not in `pilot_train`/`pilot_val`, a row
  `split` that differs from the manifest (`train`/`val`), or any puzzle seen under two splits (`SplitError`).
- Query = rows sharing `QUERY_KEYS = (puzzle, policy, state, task, candidates, teacher, scope, units, continuation)`.
  No pair ever crosses a query, so no cross-teacher / task / policy / puzzle pairs. A build call fixes one
  `teacher`, one `task` and one `scope` (several scopes present without `scope=` raises; exact, restricted-exact and
  rollout never mix). Rows from other splits are never selected.
- `certified_queries(rows, teacher, task, scope, split="train")`: pair i over j iff `rank_manifest.strict_preference`
  (UB(i) < LB(j)), only `optimal`/`bounded` rows. `unknown`, `observed`, `invalid`, `infeasible`, `tie` rows create no
  pairs. Certified ties (equal optimal) and overlapping intervals create no pair. Duplicate rows of one action merge
  by interval intersection; conflicting features/base or an empty intersection quarantines the query (counted).
- `empirical_queries(...)`: only `observed` rows. Rollout seeds are aggregated first: gap = mean over seeds common to
  both actions of ub(j) - ub(i); pair iff gap > `min_gap`; no common seed means no pair. Separate dataset, never mixed
  with certified.
- Pair geometry (lower wins): X = phi(j) - phi(i), b = base(j) - base(i) (`base` optional row field, default 0),
  raw weight min(3, separation or gap); weights are normalised to sum 1 within each state, then each puzzle is
  rescaled to total 1 (`Examples.finalize`). Rows with absent/non-finite/length-mismatched features are excluded and
  counted (`report["dropped_rows"]`); dict features convert via `rows_with_names`.
- `Examples` is the single object both models consume (identical pairs, X, b, w by construction; tested).
- `LinearRanker` (control): `dagger.fit(lam=1, T=1)` on features scaled by training-candidate std; `raw_weights()`
  returns deployable raw-unit weights. Preprocessing is fit on train puzzles only.
- `CatBoostRanker` (challenger): CatBoost PairLogit, explicit within-query pairs with the same per-pair weights,
  `baseline = -base` so `score = base - f(phi)`; lower wins. `ExpansionRanker` is the frozen fallback
  (phi, phi^2, pairwise products + the same logistic fit).
- Ablations: `feature_mask(names, drop=["sharing","pressure",<substring>])`; also `--ablate` on the CLI. Sharing keys
  `share/reuse/fanout/srel/snear`, pressure keys `press/live/slot` (substring match on feature names; override with
  explicit substrings if the teacher workers name features differently).
- Evaluation: `labelled_queries` + `evaluate(queries, scorer|None, beam)` give top-choice regret, recall of any
  optimal action in the top `beam`, and decisions changed vs argmin(base), per puzzle. Certified "optimal set" = actions
  whose UB <= all other labelled LBs; empirical optimal set is an estimate only. `paired_bootstrap` resamples puzzles
  (CI, W/T/L, largest win/loss). Regret/recall use only labelled candidates (unlabelled never scored as negatives).
- Physical outcomes: `ScoredAdapter(candidates, scorer)` is a `run_loop` hook returning a forced action; the
  teacher-side code supplies `candidates(dec) -> (forced_actions, phi, base)`. Falls back to the original action on any
  exception/NaN. Candidate-generation CPU and scoring CPU are accumulated separately. `run_policy(puzzle, adapter,
  **loop_kwargs)` returns virtual and verified physical length (`program_of`, which calls `check_program`), invalid
  rows reported, CPU. `adapter=None` is the matched control.

## Frozen choices (frozen before any validation)
- Challenger: **CatBoost 1.2.10 PairLogit** (pip install succeeded). iterations=100, depth=3, lr=0.1, l2=3,
  seed 0, 1 thread. Linear control `lam=1.0, T=1.0`. No tuning on validation. If catboost is missing,
  `make_challenger()` returns `ExpansionRanker`. Catboost is imported only inside `CatBoostRanker.fit`; nothing in solver
  imports uses it.

## Commands
Environment: `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src`
- Tests: `taskset -c 0-1 python -m unittest tests.test_rank_fit` -> 17 tests OK (~1 s).
- Smoke: `taskset -c 0-1 python scripts/rank_fit.py smoke` -> `SMOKE OK`.
- Train/evaluate once a teacher file is named (certified example; use `--kind empirical` for rollout rows):

      taskset -c 0-1 env OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src \
        python scripts/rank_fit.py pilot --rows /home/user/wt2/exchange/<stem>_rows_v1.jsonl \
        --teacher <R2|R3|R4|R5> --task <plan|group|physical> --kind certified --scope <scope> \
        [--ablate sharing pressure] [--feature-names ...]

  Output: appends to `docs/plans/rank_fit-data/results.jsonl` (resumes: skips an identical config+rows sha) and writes
  `weights_<key>.json` (linear raw-unit weights). Fit/validation CPU is a few seconds and needs no bench lane; the
  physical-length comparison (`run_policy` through an adapter) is timed work and must go on a bench lane.

## Test results (synthetic fixtures)
Covered: permutation invariance (shuffled rows give identical pairs, weights, fit), duplicate rows, conflicting
duplicates quarantined, zero-gap/certified ties excluded, unknown and overlapping-bounded rows excluded, weight cap 3
and within-state/puzzle normalisation, offset direction base(j)-base(i), absent features excluded, no cross
teacher/task/scope/policy pairs, observed rows never certified, paired-seed aggregation (not unpaired), split guard
(wrong split, unlisted puzzle, manifest mismatch, train/val leakage), unseen-scale scoring finite, ablation masks,
metrics oracle/worst, adapter NaN fallback, linear and challenger consuming identical example sets, a toy where both fitted
models prefer lower cost, and a loop integration (identity adapter reproduces control virtual/physical length on a
tiny practice puzzle). On the toy, validation regret: base 2.0, linear 0.0, catboost 0.1 (synthetic; says nothing
about real teachers).

## Limitations / not done
- Phase 1 only: nothing fitted on real labels; no verified-length comparison; no gate statements.
- Feature extraction for candidate actions at decision time is the teacher workers' code; the adapter only takes
  `candidates(dec)`. Inference CPU of a real feature extractor is therefore not yet measured.
- Challenger is frozen but untested against real label sparsity; with few pairs catboost may merely overfit. The
  decision rule remains the plan's R6-to-R7 gate against the strongest matched control, not pair accuracy.
