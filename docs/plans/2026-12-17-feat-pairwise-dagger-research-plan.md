---
title: Pairwise ranking with exact and rollout teachers - Plan
date: 2026-12-17
type: feat
---

# Pairwise ranking with exact and rollout teachers - Plan

## Decision

Find out whether we can choose better target groups and arithmetic plans, then learn the decisions cheaply enough to improve verified 48-register programs at equal CPU.
The primary research question is whether the teacher changes a consequential decision.
A faster imitation of an already cheap selector has little value on its own.

**Start from solver commit `27d340a7ca3a97de3642425cb11f308f7d9a6b56` on [pulse/u7-sb-alternatives](https://github.com/mabolivar/kaggle-santa-2026/tree/27d340a7ca3a97de3642425cb11f308f7d9a6b56).**
This plan lives on PR #1 separately. Give the plan to every worktree.
The U7 commit includes U2, the helper oracle, the DAgger implementation and U7. Keep the solver revision frozen across arms.

| Unit | Owner and exclusive stem | Start | Deliverable |
|---|---|---|---|
| R0 | Coordinator, rank_manifest | First | Frozen splits, schema example and budgets |
| R1 | Baseline, rank_baseline | Wave 1 | Reproducible π7 and U7 controls |
| R2 | Proof teacher, rank_bounds | Wave 1 | Yield and validity of certified pairs |
| R3 | Plan teacher, rank_plans | Wave 1 | Forced-plan costs and downstream regret |
| R4 | Group teacher, rank_groups | Wave 1 | Test whether choosing better window partners helps |
| R5 | Allocation teacher, rank_physical | Wave 1 | Physical choice reversals and avoidable cost |
| R6 | Ranking, rank_fit | Schema work in parallel, fit after a teacher passes | Linear control and one challenger |
| R7 | Policy, rank_policy | Only after R6 passes | On-policy data aggregation and held-out decision |

If compute is limited, prioritize R1, R4 and R5. R3 is the shared local benchmark. R2 is a small feasibility study.
R1–R5 use the frozen solver directly. No worker waits for another worker's implementation.
Only R0 integrates branches and posts the consolidated result. No reviewer agents required.

## Evidence and scope

- [Existing DAgger report](https://github.com/mabolivar/kaggle-santa-2026/blob/27d340a7ca3a97de3642425cb11f308f7d9a6b56/report/dagger.md) and `src/santa/dagger.py` already implement cost-sensitive pairwise logistic ranking. π7 improved on π4 by 3.2% after LNS in the reported held-out comparison. The old teacher used four rounds and a terminal estimate. The report points to scratch training files. Reproduction must work without them.
- [U7 report](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7811580054) found a strict local advantage over the pinned anchor in 46 of 982 rounds. A 56-instruction allocation swing on one ID exceeded typical local gains. U7 commits only the first target in a window and regenerates the rest.
- [Consolidated results](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7811672102) motivate a physical evaluation and fresh controls. The development retry rule was chosen after seeing results. Freeze it before evaluation.
- No default changes, overwriting existing weights, Kaggle submission, full scored run, new paid services or unattended large training jobs. Keep all new policies opt-in. Disable a failed experiment by omitting its adapter.

## R0. Launch contract

> Create the manifest and distribute it with this plan. Dispatch R1 through R5 in separate worktrees and let R6 build its reader against synthetic fixtures. Reserve timed benchmark capacity, gate training on measured teacher value, and publish one table of results and blocked items. Do not dispatch R7 yet.

Each worker owns only `src/santa/<stem>.py`, `scripts/<stem>.py`, `tests/test_<stem>.py` and `docs/plans/<stem>-results.md`. Store generated records under ignored local output paths. Exchange hashes and locations. Keep core solver code unchanged. Use independent output directories. Give each script a --help entry, a deterministic smoke mode and a manifest-driven pilot mode. No concurrent timing on the same CPU.

1. Pin input hashes, solver SHA, environment, thread counts and seed 0. Reserve all scored puzzles for evaluation. On practice data retain the original every-fourth validation split in the original order if reproducible. Freeze a separate final set of scored IDs disjoint from previous development, training, tuning and reported test IDs using available manifests. Document historical exposure to incumbent construction. If provenance is incomplete label the set exploratory. Never split states from one puzzle or its variants across partitions.
2. Proposed pilot caps are 24 training puzzles, 12 validation puzzles, stratified by family and bit length, four states per puzzle spread over construction, and 30 CPU minutes per worker for the pilot. Select stable hashed IDs within strata. Share the same IDs and sampling rule. Preserve a uniform sample before oversampling disagreements. Stop at the cap and report missing coverage. Keep training labels off validation and test. If data is unavailable, run synthetic correctness checks and report exactly what benchmark is blocked.
3. Canonical U7 control uses `pulse_sbalt.construct_alt` with pool K=128, nalt=8, exact mode, window=3 and the existing 200k selection node cap. Also measure the anchor with nalt=1. Freeze the same pool-96 retry on both sides by running both widths and keeping the shorter valid program for the end-to-end comparison. Charge both. Use the K=128 path alone for comparable training snapshots. Keep π7 as a distinct legacy reference.
4. Workers can independently reconstruct snapshots by mirroring the pinned construction loop in their adapter. Verify zero intervention gives the same ordered definitions and replayed result as the pinned solver. Record the state immediately before a commitment, including starts, value limit, ordered definitions and positions, remaining targets, anchor, ordered window, available candidates and caps. Save executable recipes. A set of values alone loses allocation history.
5. Record one JSONL row per action per state. Include schema version, manifest hash, puzzle and split, policy and iteration, state hash, task, action ID, candidate-set hash, witness reference, feature vector, teacher and scope, objective units, lower and upper bounds, status, continuation rule, CPU, seed and verification. Hash canonical serialized content. Use null for missing costs. Example shape below abbreviates witness storage.

```json
{"v":1,"manifest":"m1","puzzle":"toy","split":"train","policy":"u7","iteration":0,"state":"s1","task":"plan","action":"a","candidates":"c1","witness":"w1","features":[4,2],"teacher":"R3","scope":"fixed_lists","units":"window_writes","lb":5,"ub":5,"status":"optimal","continuation":"window3","cpu_s":0.01,"seed":0,"verified":true}
```

Compare actions only inside the same state, task, candidate set, teacher scope, cost units and continuation protocol. Record separate rows for different teachers. Aggregate paired rollout seeds before producing empirical labels. Keep the originating puzzle and policy in every join key.
A strict preference requires UB(i) < LB(j) for certified labels. Retain equal costs as ties, overlapping intervals as unresolved and interrupted runs as unknown unless independently valid bounds suffice. An empirical rollout length is an observed cost, never a proof of optimality. Group by puzzle for uncertainty estimates.

## R1. Reproduce the baseline

> Reproduce π7 inference and the U7 anchor and exact controls. Provide a deterministic state collector, checksums, timing and a small training smoke test. Identify any missing training provenance. Do not depend on a private scratch directory.

- Read `report/dagger.md`, `dagger.load_pol`, `solve_vr`, `lookahead`, `fit` and `dagger_weights.json`. Load pi7 explicitly because the default may select pi4. Reproduce the pinned policy's width sequence and budgets. Record exact settings. Compare an instrumented run against the unmodified run program for program.
- Rebuild a minimal persistent collection and fitting command from the checked-in functions. Check that zero correction recovers the base ordering, swapping a labeled pair and its sign preserves the loss, and a fitted toy pair favors lower cost. Separate inference reproducibility from recovering historical weights.
- For U7 compare anchor, exact and an extra-compute anchor attempt. Replay all programs. Export the unchanged control scores and CPU distribution. A baseline mismatch blocks comparative claims for that policy until resolved.

## R2. Certified preferences from partial searches

> Measure how often exact search can order two forced actions before either optimum is known. Stop if certificates are rare, expensive or concentrated only on toys. Never turn an interrupted search into a negative label.

- Use `helper_pulse.decide` on small subproblems and real two- or three-target windows. Fix the same safe pool S and remaining obligations D. Replay each forced action, count its new writes c once, augment S with its produced values and remove satisfied obligations to obtain D'. Query with free = goals = D' in the unlimited-retention model.
- For each action LB = c + |D'| + certified helper lower bound (zero if absent). A replayed continuation supplies UB = c + actual remaining writes. Use prior exhausted budgets only where scope agrees. Do not transfer restricted first-helper failures, list minima or heuristic misses to unrestricted lower bounds. Stop each comparison as soon as intervals separate. Start with k=0,1,2 and equal round-robin node allowances. Also compare against the cheap cardinality bound alone.
- On tiny exhaustive fixtures verify every emitted preference against forced-action BFS. Include ties, overlapping intervals, timeout, an action satisfying multiple goals, changed starts and changed value limits. Test [35,39] vs [42,45] and [35,39] vs [37,41]. The latter must abstain.
- Report distinct real states with strict pairs, disagreements with the anchor, extra certificates beyond cardinality, CPU per additional informative state and what fraction came before full solution. Require zero false certificates. Defer if no additional actionable real-state disagreement appears or if full enumeration is cheaper. R2 labels remain relaxed and require physical validation before training a score policy.

## R3. Exact window teacher

> Price the first target's alternatives by forcing each choice and exactly optimizing the remaining lists. Compare the local ordering with a completed program. Measure how much value remains beyond directly calling U7.

- Use `pulse_sbalt.alternatives`, `fixture_for` and `pulse_union`. Freeze one common pool and the same three targets. Pin the first target to each candidate in turn before option pruning. Keep other lists unchanged, prefixes off, same node cap. Count distinct new values in the whole union once. Keep original recipe identities for physical tests.
- Check forced costs against Cartesian enumeration on tiny fixtures. The minimum completed forced cost must match the free optimum when all solves are exhaustive. Replay union witnesses. Treat capped feasible results as upper bounds. Include equal-value recipes, an expensive first plan enabling sharing, and a timeout.
- Compare immediate writes, anchor, exact joint cost and, on a sampled subset, the old four-round heuristic where action semantics agree. Commit only the first plan, regenerate and finish with the same continuation from each fork. Record full verified length. Measure disagreement, ties, regret, downstream sign reversals and CPU.
- Defer imitating U7 if its direct call is cheaper or if forced choices rarely matter. Retain labels for testing richer windows or physically informed reranking only when those improve on direct U7.

## R4. Learn which targets to solve together

> Keep the first target fixed. Test whether changing its two partners yields better first actions and shorter finished programs than U7's next two by price. Establish the opportunity before fitting a group ranker.

- At each sampled state take the first target i and up to five next targets in price order. Generate each list once. Include the original triple and enumerate up to ten partner pairs. Handle fewer than three remaining targets with the original control.
- Compute affinity C(i)+C(j)−C(i,j) from identical frozen lists. Compare the original order, seeded random partners, the best sum of pair affinities and an exhaustive sampled-triple teacher. Avoid comparing raw union costs of different goals. Use the sum of standalone minima minus joint cost for each triple as its local savings. An alternative diagnostic is the cost of pinning i to its anchor minus the free optimum for that triple.
- Deduplicate identical first actions across triples and fork once per distinct first action. Finish the same full puzzle with a fixed continuation. Use the best realized outcome as an offline opportunity estimate only. Never use future outcomes or exact affinity as a cheap feature unless its online computation is charged.
- Include synthetic shared and independent families, equal-cost partners and a case where pairwise affinity misses three-way reuse. Report how many alternative groups change the committed action, improve verified length and survive the time charge. Defer if more groups yield the same action or no reproducible physical benefit. If useful, train a partner scorer and pass its shortlist to the exact selector.

## R5. Learn physical allocation cost

> Test how often virtual rankings reverse after scheduling into 48 slots. Identify avoidable losses on decisions the solver can actually change. Separate the benefit of changing pool width from the benefit of learning.

- From identical snapshots fork the anchor, the U7 action and up to two distinct near-tied alternatives. Preserve different recipes even for identical value sets. Complete each with the same continuation. Use `virtual_registers.squeeze`, then `verify.check_program`. Record required closure size, exact-fit flag, physical length, additional writes and invalid outcomes. Keep failures separate from finite costs.
- Measure how often the lower virtual cost loses physically, including ties broken by allocation. Compare K=128, symmetric K=128/96 retry and a cheap deterministic pressure rule. Account for all retries. Record allocation overhead separately from changes in the completed DAG caused by the fork.
- Candidate features must exist before committing the plan. Try current live-value estimates, added dependencies, fan-out, last-use estimates, critical depth and pressure near 48 slots. Future liveness, final closure and allocator outcomes are label data only.
- Test below-cap capacity, forced pressure, alternate definitions, overwrite of a last-use operand and invalid schedules. Report paired physical regret by puzzle, concentration in the largest win and residual opportunity after retry. Defer a learned correction if a deterministic rule or retry explains the benefit.

## R6. Pairwise ranking

> Build the shared reader and tests immediately. Fit only a teacher that passes the pilot gate. Keep plan and group decisions separate. Compare the existing linear pairwise loss with one inexpensive nonlinear challenger on identical examples.

1. Generate same-state pairs with strict preference. Use the repository convention that lower scores win. For preferred i over j, feature difference is φ(j) − φ(i), offset is base(j) − base(i). Weight by min(3, certified separation or observed gap), normalize within state, then balance puzzles. Never construct all cross-teacher pairs. Keep a separate empirical dataset and compare teacher-only arms before any mixture.
2. Start with `dagger.fit` and a scalar score per candidate. Use CatBoost PairLogit with explicit within-query pairs if available, or a fixed nonlinear feature expansion with the same logistic fit. Freeze the choice before validation. Keep optional dependencies out of solver defaults. Fit preprocessing on training puzzles only.
3. Keep a strong anchor. Compare unchanged policy, a deterministic heuristic, linear ranker, nonlinear challenger and direct teacher with actual inference CPU. Use cheap pre-decision features for arithmetic size, residuals, predicted sharing, target membership, window context and pressure. Include ablations for sharing and pressure. Never train on IDs, teacher outputs or future solver statistics.
4. Test permutation invariance, duplicate pairs, zero-gap ties, unknown labels, absent features and unseen puzzle families. Report top-choice regret, recall of any optimal action at beam width, decisions changed, verified lengths and CPU. Accuracy on easy loser pairs alone cannot promote a model.

## R7. On-policy aggregation

> Run at most two new data-aggregation rounds for the best qualifying policy. Compare with one-shot learning and with direct teacher use. Stop at the first failed validation gate.

- Roll out the current student on training puzzles, log actual visited states and relabel with the selected teacher. Use half the query budget for uniformly sampled states and half for low-margin decisions or disagreements. Deduplicate by state and candidate context. Keep prior rounds and normalize round contributions. No validation or test feedback in the training corpus.
- Refit from the accumulated rows. Compare at equal teacher-query count with extra static labels from the initial policy. Keep the original fallback for missing or invalid predictions. A learned score may order exact search branches. It cannot certify infeasibility or remove branches in proof mode.
- Freeze one policy and protocol before the final screen. Use identical CPU, downstream LNS seeds 0 and 1 and 10 seconds per seed on both sides, including an extra control attempt if it fits the total budget. Report raw and post-LNS performance separately. Roll back by disabling the adapter and retaining π7 and the U7 control.

## Decision rules and reporting

These are proposed screening thresholds. Freeze them before looking at outcomes. Small pilots estimate opportunity and cannot establish a competition-wide gain.

| Gate | Advance when | Otherwise |
|---|---|---|
| Correctness | Replay, provenance, split checks and tiny reference tests pass | Quarantine the failing labels |
| Teacher to R6 | At least five distinct training puzzles show an actionable change, and paired completed-program savings remain positive after dropping the largest winning puzzle | Report sparse or misleading labels and stop that route |
| R6 to R7 | Verified validation length improves over the strongest practical matched control at equal CPU, with no additional invalid rows and positive savings after removing the largest win | Keep the simpler control |
| R7 to confirmation | Aggregation beats the one-shot learner and static-label control on validation under the same budget | Stop aggregation |
| Final evaluation | Frozen policy improves the primary paired verified total on unseen puzzles at matched cost, with uncertainty reported | Document the result and defer promotion |

The teacher gate applies to a deployable teacher rule or a predeclared ranking rule evaluated against physical outcomes. A hindsight minimum across rollouts is an upper estimate of available savings. If only hindsight wins, allow a cheap cross-fitted linear feasibility probe on training folds only, and apply the same gate to its out-of-fold decisions before broader training.
Reserve the final evaluation for a separate owner decision on cost and sample size. If insufficient data remain, report inconclusive. Do not refill a test set after inspecting outcomes.

For every arm return commit, exact commands, input and output hashes, seeds, hardware, solver and teacher budgets, label coverage, invalid and missing rows, paired wins/ties/losses, summed verified instructions, CPU and wall time. Include a paired bootstrap interval resampling puzzles, and show the largest gain and loss. Count timeouts with the same verified fallback. Report offline labeling cost separately from online inference. Compare portfolio savings against a frozen reference only when available. Never count multiple forks of a puzzle as independent wins.

## Deferred extensions

- If R3 and R4 show that most states lack distinct usable plans, prioritize generator diversity. Mine recurring shared subexpressions from training DAGs, then compare a small set of deterministic LLM-proposed generators against existing generation at fixed cost. Review generated code before execution. Hold evolutionary search and any paid model runs for a separate decision.
- If useful alternatives exist but teacher calls are expensive, prioritize R6 distillation. If the strongest teacher is already cheap, keep calling it directly.
- Defer large neural architectures, global Pulse restarts, learned proof cuts and unrestricted column-generation claims. Revisit only with measured evidence of a specific bottleneck.
