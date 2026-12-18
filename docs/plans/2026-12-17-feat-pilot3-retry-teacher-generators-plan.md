---
title: Isolate retry costs, audit expert labels and diversify construction - Plan
type: feat
date: 2026-12-17
---

# Isolate retry costs, audit expert labels and diversify construction - Plan

## Orchestrator

> Start three independent pilot3 workers N, D3 and G2 from [pilot2/integration](https://github.com/mabolivar/kaggle-santa-2026/tree/4f6f26af616946d2b66374a4b939256a10ec3ddf) at `4f6f26af616946d2b66374a4b939256a10ec3ddf`. Pass this document to each worktree explicitly. Freeze one manifest, experiment definitions and seeds before results. Publish the starting protocol and final paired table in PR #1. Stop after the diagnostics. Use no reviewer workers.

The docs branch contains this handoff. The solver base contains the experiments. Read the [previous wave](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7820948817) and `docs/plans/pilot2_manifest.json`. The primary decision is whether R8 adds value after removing conditional width retry.

| Owner | Files stem | Issue | Proposed hard CPU cap |
|---|---|---|---|
| N | pilot3_retry | #6 and #8 | 1,800 s |
| D3 | pilot3_labels | #5 | 900 s |
| G2 | pilot3_generators | #7 | 900 s |

Use separate worktrees and branches. Each worker owns only its stem in `src/santa/`, `scripts/`, `tests/test_<stem>.py` and `docs/plans/<stem>-results.md`. No cross-worker dependencies. Keep defaults unchanged. Include warm-up, compilation, failed attempts, construction and verification in each ledger. No pooling or automatic extension. Profile first, reserve time for verification and report incomplete coverage. Pin benchmarks to isolated single-threaded lanes. Serialize if necessary.

## N. No-retry control

> Compare three allocation policies starting from the same anchor width-128 DAG on the original C14 IDs. Determine what survives local search and what comes from avoiding a different construction. No U7 grid or new IDs.

Use `src/santa/rank_alloc2x2.py`, `scripts/rank_alloc2x2.py` and `rank_schedule.schedule_squeeze`. Preserve the pinned control and add isolated adapters.

| Arm | Allocation | Retry |
|---|---|---|
| A | Original squeeze | Existing conditional K=96 rule |
| N | Original squeeze | Never |
| R | R8 on the identical K=128 graph | Never |

- R minus N estimates scheduling alone. N minus A estimates removing retry. R minus A measures the combined policy. Verify that R reproduces pilot2 B where no residual retry occurred. If R8 still misses, report the difference from B explicitly.
- Verify all entering programs and retain the best verified start if LNS loses. Missing legal starts count as failures. Test exact fits, forced rebuilds, rejected retries, failed allocation, stale cache keys and different budgets for identical inputs.
- Primary comparison is retained verified length after identical 10 s LNS with seeds 0 and 1. Separately repeat under the previous matched-total-CPU rule with a common per-ID budget, accounting for pre-LNS CPU. Reuse stored work only for the same solver behavior, puzzle, program hash, LNS configuration, seed and allocated seconds. Show cached versus measured rows, charge logical deployment costs consistently and count actual execution separately.
- Freeze the order of C14 before timing. Prioritize 0357 and 0494 for attribution while reporting the full denominator. Distinguish unchanged inputs, reorderings of a common DAG and replacement DAGs. Record raw and retained costs, closure size, rebuilds, retry choice and CPU. Do not assume same-DAG schedules enter LNS identically.
- Advance R8 as a score hypothesis only if R beats N at matched total CPU, stays favorable after removing the largest win and has no new invalid rows. If N matches R and beats A, prioritize simpler no-retry evaluation. If effects are comparable to timing noise, retain the runtime finding separately. No default decision from C14.

## D3. Reprice the teacher without retraining

> Audit whether changing allocation changes expert preferences on the existing DAgger states. Separate training-label changes from rescoring frozen student outputs. No new model fitting.

- Reconstruct observed training states from `santa_dagger_pilot.Sim`, recorded histories and candidate hashes. Replay the old expert first. Keep action order, definitions, continuation, seeds and tie rule fixed, then apply R8 to both completed alternatives. Include allocator identity in cache keys. Report unreconstructible rows instead of substituting the current student state.
- Use training states for diagnostics. Keep practice_0113 and 0121 as separate previously exposed validation case studies. Never fit to them. Distinguish unique states from repeated labels across seeds and arms.
- Report old/new costs, strict preference reversals, ties, non-anchor labels, regret margins and the number of distinct puzzles affected. Break out rounds 6/12 versus 18/24. Test equal virtual cost with different physical costs, deterministic tie-breaking and a missing witness. Replay both alternatives.
- Recommend a separate replication only if actionable corrections recur across puzzles and are observable before the decision. If labels barely change, report that finding and defer scaling. Preserve any future matched Static/DAgger comparison with resampled training puzzles and at least three seeds as a proposal only.

## G2. New arithmetic construction ideas

> Find out whether a different way to generate candidates produces useful executable choices. Screen novelty first, then evaluate a bounded continuation. Do not start an evolutionary search.

- Reuse the previous practice split and `rank_generate` routines. On training data inspect why the existing chain loses at the next decision and why shared quotients miss the active window. Freeze at most two deterministic ideas before benchmarking. One option is selecting a partner by target difference or shared residual before forming the window. Another is pricing a chain after one additional replanning step.
- Separate proposal changes from scoring changes with one-factor controls. Keep the existing anchor, same candidate cap and same generation CPU. Log eligibility, proposals generated, distinct executable first actions, actual commitments and elapsed CPU. Require legal positive integer witnesses from the same available pool. Test cyclic imports, duplicate values, exact division and the zero-coverage case.
- If fewer than five training puzzles change first commitments, stop before downstream tests. Otherwise freeze the rule and compare verified full-program lengths on practice validation under identical R8 allocation. Report immediate, next-window and final differences separately. A hindsight minimum is diagnostic only.
- Defer unless savings survive dropping the largest win. Record promising mathematical motifs for future LLM-assisted generation. No paid calls or automatic execution of generated code.

## Reporting and stop

Return a commit, commands, versions, hashes, per-puzzle rows, missing cases, actual CPU, matched-control delta, wins/ties/losses, largest gain/loss and decision per worker. Average repeated seeds by puzzle. Report paired uncertainty where meaningful. State when results are inconclusive. Keep all new outputs opt-in.

No fresh evaluation, no reserved 100, no reuse of the 40 incidence IDs for tuning, no submissions, no default changes and no unapproved expansion. Prior to any future holdout, exclude the union of historical evaluation manifests. The coordinator should report in PR #1 and wait for the next decision.
