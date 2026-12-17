---
title: Parallel Pulse experiments for Elf Calculator - Plan
type: feat
date: 2026-12-17
---

# Parallel Pulse experiments for Elf Calculator - Plan

## Decision and scope

Can we find shorter verified programs by solving small overlapping problems, or exclude more impossible budgets at equal CPU?
Run five independent experiments from PR #1, solver baseline `93a4bc56279bc2dd967fd6b6ee065779739ff08b`.
Unit IDs are local to this document. In particular, U4 here is separate from the original U4 shared-helper screen (M12).
The owner will dispatch work through an external orchestrator.
M12 keeps its original U4 comparison and reports separately.
None of these experiments requires its code or changes its control.

Read the [research note and tiny reproducer](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7806054665), [M11 results](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7805365873), `docs/plans/m11-spec.md` and relevant sections of `docs/plans/pulse-progress.md`.
Existing U3 already repairs private cones.
M11 already tests live meets.
The questions below concern what those methods missed.

| Unit | Exclusive file stem | Independent first result | Evidence needed for next step |
|---|---|---|---|
| U1 | pulse_families | Does a capped list retain useful alternatives? | Higher joint coverage at fixed list size and cost |
| U2 | pulse_union | Does joint selection beat greedy selection? | Lower union cost on identical lists within budget |
| U3 | pulse_slack | Do projected helper bounds prune cheaply? | More completed proofs or less CPU for equal proofs |
| U4 | pulse_overlap | Can we expose shared work between cones? | Shorter replayed repairs at equal CPU |
| U5 | pulse_join_audit | Why are joins uncompetitive? | Earlier affordable verified opportunities |
| U6 | Coordinator only | Combine surviving parts | Verified gain over strongest matched control |

## Parallel contract

Use a separate branch and worktree per unit from the same frozen revision.
A worker owns only `src/santa/<stem>.py`, `scripts/<stem>.py`, `tests/test_<stem>.py` and `docs/plans/<stem>-results.md`.
Use adapters around existing code.
If instrumentation requires a core edit, return a separate proposed patch to the coordinator and keep measurements on an isolated branch.
Only the coordinator edits shared logs or PR summaries.
No default changes, new required dependencies, full runs, submissions or automatic promotion.

**Fixture v1.** Exchange one JSON object per line.
Use integer values, sorted unique arrays, a common safe entry pool S, missing obligations D disjoint from S, and T containing all original targets.
For a repair, D includes every removed value needed outside the cut.
An alternative is self-contained from S and ends with its named goal.
Each witness step is [result, operator, left, right] in execution order.
Convert explicitly to the repository Recipe order (operator, left, right, result) at the boundary.
Use exact positive arithmetic within limit, allow repeated operands, forbid duplicate writes in a relaxed witness.
The coordinator validates keys and replays inputs before combining branches.
This common fixture is sufficient to start U1 and U2 independently.

```json
{"version":1,"id":"share-7","limit":20,"S":[7],"D":[11,15],"T":[11,15],"plans":[{"goal":11,"steps":[[1,"/",7,7],[2,"+",1,1],[4,"+",2,2],[11,"+",7,4]]},{"goal":15,"steps":[[1,"/",7,7],[2,"+",1,1],[4,"+",2,2],[11,"+",7,4],[15,"+",11,4]]}]}
```

Here the union costs five writes.
T is used for ranking only in U1.
An output in T is never an available operand until it exists.
Keep alternative recipes for the same value when physical scheduling could differ.
Return selected indices into the input plans array, a replayable combined witness and a status.
Separate feasible, exhaustive restricted optimum, certified infeasible within stated scope, and unknown.
An interrupted run may return an incumbent with unknown optimality.

**Measurement defaults.** The coordinator freezes IDs, input hashes, baseline, seeds (start with 0), hardware, and caps before comparing.
Use the existing dev30 manifest including all 37 IDs for real screens, with one worker and 2 CPU seconds per arm per ID including construction, indexing, verification and fallback.
Run paired timings serially on an isolated core or isolated equivalent machines.
Development can run in parallel.
Use deterministic work caps for correctness and report CPU and wall time separately.
Report overruns and failures explicitly.
If real inputs or verified v18 are missing, finish synthetic work and identify the blocked comparison.

Each worker returns a commit, commands, configuration, per-case machine-readable results location and checksum, aggregate table, worst counterexample and keep/defer decision.
Separate raw verified lengths, paired wins/ties/losses on common valid IDs, invalid/missing rows, and marginal savings over v18.
Charge the control the same total budget, including an extra baseline attempt where appropriate.
No score claim from proxy costs, tiny proofs, selectively successful rows or free offline computation.

## U1. Alternative derivations

**Prompt for the pool worker**

> Implement U1 under the parallel contract. Reproduce the tiny coverage experiment independently, then find out whether a small diverse list keeps locally expensive derivations that save writes jointly. Export fixture v1 for U2. Stop after the capped comparison and report where coverage is lost.

1. Use `arithmetic.py` and an independent forward BFS on value sets with limit 20, starts {2,3}, {2}, {3}, {4}, {5}, {7}, every unordered disjoint target pair.
Keep inclusion-minimal feasible sets per goal with witnesses.
Compare all ties to an independent joint optimum.
2. Reconcile 1,008 cases and the expected exact coverage counts 915, 1,007, 1,008 for shortest writes plus 0, 1, 2 and 1,000, 1,008 for minimum helpers outside T plus 0, 1.
Freeze the {7} example as a regression.
If counts disagree, isolate the first mismatch before proceeding.
3. At K = 4, 8, 16 compare shortest-first, helper-first and helper-first with distinct intermediate sets favored on ties.
Use a deterministic tie break and identical candidate generation.
Score tiny pairs by exhaustive cross-product, independent of U2.
Report generated versus retained coverage, CPU, peak list size and memory.
4. For real samples use bounded candidate generation from existing single-target recipes, retaining witnesses from the same pool.
Use starts and pairs of missing targets as the independent real input until repair cuts are available.
Never enumerate the entire real value range.
Report whether useful overlap survives at fixed K and equal CPU.
Defer expansion if no gain over shortest-first or if generation consumes the budget.

## U2. Minimum union selection

**Prompt for the selection worker**

> Implement U2 using the embedded fixture and your own generated families immediately. Build an exact restricted selector and a greedy control with identical inputs. Replay every winning union. Accept U1 JSONL later without importing its code. Report selection gains and solve time separately.

1. For each goal choose one listed plan.
Minimize the number of distinct new results across selected plans, including goals.
Use a small branch-and-bound over plan indices with incremental set costs and a greedy incumbent.
A safe lower bound adds the largest individual minimum incremental cost among unresolved goals to current cost.
Summing these minima can double-charge helpers.
2. Compare with greedy minimum additional writes in fixed goal order and best of budgeted order restarts.
Allow a goal already produced incidentally to be covered by its witness prefix by adding these prefixes to all arms before selection.
Reject malformed inputs.
Concatenate selected witnesses in deterministic order, skipping held results, and replay.
3. Cross-check against Cartesian enumeration on small random families and adversarial duplicate definitions, repeated operands, missing goals, cycles, tied costs and forced timeouts.
An empty list after prefix expansion proves only a missing restricted solution.
4. Screen groups of 2–4 goals at K = 4, 8, 16.
Report search nodes, timeouts, improvements and best remaining bounds.
Stop if greedy already captures all savings at matched CPU.
Defer column generation and any global lower-bound interpretation of the restricted optimum.

## U3. Resource bounds from projected demands

**Prompt for the proof worker**

> Implement U3 as a controlled ablation against existing exact reverse search. Prove the resource update and projection rule, test every cut on tiny instances, and measure net proof throughput. Keep all incomplete searches unknown. Stop if the new bound cannot pay for itself.

1. Read `target_pulse.exact_search`, `helper_pulse.decide` and `pulse_types.Query`.
With D outstanding and b writes remaining, define s = b − |D|.
For a reverse step removing v let f count distinct operands outside S ∪ (D ∖ {v}).
Then |D'| = |D| − 1 + f, so s' = s − f.
Test f = 0, 1, 2, repeated operands, operand equal to v, negative slack and zero slack.
This identity alone reproduces the existing cardinality bound.
2. For a nonempty projection Q ⊆ D ask whether Q can be built from S ∪ (D ∖ Q) with at most s new values outside S ∪ D.
Use the relaxed helper oracle with starts S ∪ (D ∖ Q), free Q and goals Q, checking the API's closure semantics.
Any feasible full program projects to such a witness by skipping the granted writes.
Only a complete negative answer excludes the parent.
Combine bounds by maximum.
Test singletons and pairs in deterministic order, starting with s = 0, 1, 2.
3. A clean failure at allowance k applies to allowances ≤ k in the identical context.
Round a queried allowance up when reusing a failure.
Key by starts, granted values, free set, goals, limit and model.
Never propagate path-dependent cuts, heuristic recipe omissions, interruptions or cross-context misses.
Test against the unsafe {1,4} converse and changed grants.
4. Compare baseline, accounting alone, projections and projections with reuse on the existing 5,430 tiny cases.
Check pruned states against independent exhaustive truth and replay positive witnesses.
Use identical search order and caps, record preprocessing, lookups, extra cuts beyond baseline, completed decisions and CPU.
Only if correct and cheaper, screen a frozen sample of real repair queries from existing U3.
If grants make projections trivial, document the hit rate and stop.
No whole-puzzle proof claim from local cuts.

## U4. Overlapping repairs on large incumbents

**Prompt for the repair worker**

> Implement U4 using existing v18 programs, pulse_dag and the existing helper oracle. Compare shared-boundary neighborhoods with the current private-cone repair at equal CPU. Export safe entry pools for later use. Work independently of the new selector and M12.

1. Lift a verified incumbent using `path_relinking.lift`.
Use the existing `pulse_dag.try_neighbourhood` as control.
Select groups of 2–4 output roots with common ancestors or a shared helper with multiple users.
Grow the union backward, allowing removal of a shared ancestor while preserving its value as an obligation if any consumer stays outside.
Log cuts that differ from the control.
2. Define N as removed definitions, D as removed targets and removed values used outside N, S as starts plus kept non-descendants of N.
Validate that the kept definitions providing S can execute before repair.
Exclude circular imports.
For strict improvement in virtual writes use k = |N| − 1 − |D|.
Skip negative k and initially restrict to k ≤ 2.
Track excluded cuts separately.
3. Invoke existing exact helper search with D as free outputs and goals.
Splice only acyclic witnesses, allocate with `virtual_registers.squeeze`, then use `verify.check_program` on the entire puzzle.
Keep the incumbent on timeout, allocation failure, invalid replay or lack of strict physical improvement.
A local miss covers only the stated pool and budget.
4. Test external consumers, descendant leaks, targets used as helpers, register pressure, no-op and forced timeout.
Report the funnel from distinct cuts to feasible rewrites, virtual savings, allocation losses, verified savings and CPU.
Export S, D, T and baseline derivations in fixture v1 with cut metadata in a sidecar keyed by ID.
Defer if no verified gain over private cones.
If virtual wins disappear, identify the first scheduling failure before proposing further search.

## U5. Diagnose bidirectional completion

**Prompt for the joins worker**

> Implement U5 as a bounded diagnostic around bidir_pulse. Explain whether missed opportunities come from prefix choice, arrival time, bridge selection or intrinsic cost. Start with trace replay. Only test a live change if a replayed opportunity exists, and keep the diagnostic separate from score claims.

1. Reproduce the M11 start-only, direct and bridge controls with the same caps and fallback.
Use the reported 7,101 cost-pruned meets out of 7,105 as a reference, recording drift.
Log prefix pool and witness, reverse demands and suffix, arrival side and sequence, incumbent at arrival, remaining budget, filter reason and verification.
Bound trace size and disclose truncation.
2. On a deterministic sample of at most 64 reverse labels and 64 forward labels per ID, replay all pairs offline.
Separate pairs available at decision time from future arrivals.
For one prefix A compute missing M = D ∖ A.
Never union incompatible prefixes.
Use the existing distinct-write check and permit at most two extra helpers in a bridge.
Cap offline work at 2 additional CPU seconds per ID and label unexamined pairs unknown.
3. Compare the current top-four coverage and max-demand filters with ranking by estimated total executable cost including the useful prefix, bridge and suffix.
Trim unused prefix definitions only after dependency closure.
Replay and compare with both the incumbent at arrival and final start-only result.
Test forward-last arrival, dominated expensive meets, missing maximum, incompatible pools and truncated traces.
4. If no affordable verified improvement exists in the sample, stop.
If a same-time opportunity survives, try one opt-in ranking change under the original online budget.
Future-only wins are diagnostic.
Report candidate counts, time spent, failed verification and final matched score.
Do not reopen broad live bidirectional tuning.

## U6. Orchestration and decision

**Prompt for the orchestrator**

> Freeze one base SHA and input manifest. Launch U1 through U5 concurrently in isolated worktrees using each unit's prompt and the full parallel contract. Leave M12 unchanged. Serialize competing benchmarks on shared hardware. Collect independent commits, exact commands, raw rows and decisions. Run only the conditional integrations below. Post one consolidated table on PR #1 and stop before any default change, submission or large rerun.

- Start U1–U5 without waiting for each other.
Validate the sample exchange first.
If a worker is blocked on data, keep other workers running and label synthetic results separately.
- Once U1 and U2 pass correctness, cross the best capped family and shortest-first family with greedy and exact selection on the same inputs.
If U4 exports safe cuts, use them for this comparison even if its own oracle timed out.
Compare against the original repair and replay in 48 slots.
Charge end-to-end CPU including generating alternatives.
If there is no physical gain, stop integration and identify the failing stage.
- Keep U3 independent.
Only carry it forward for proof work if it completes more certified decisions at fixed cost or the same decisions faster with no discrepancies.
Keep U5 independent unless a live improvement survives.
- Incorporate M12 when available.
Few proposals make U1 coverage the priority.
Many proposals with poor combinations favor U2.
Virtual gains lost in allocation favor U4 diagnostics.
If M12 wins, preserve it as a comparator and propose fresh confirmation before promotion.
- Report each arm's denominator, baseline, cost, uncertainty and decision.
For a positive score screen propose a frozen fresh paired comparison against the two-seed LNS portfolio, with identical downstream LNS and total CPU.
Do not reuse the development sample as confirmation.
A correctness discrepancy blocks that arm immediately.
Retain negative results and reproducers.
Rollback consists of leaving experimental entry points unused.

## Scope of evidence

The tiny derivation result assumes unlimited retention and complete families.
The exact selector certifies only the supplied list optimum.
Physical feasibility requires a full replay.
A whole-puzzle optimum needs a valid global lower bound matching a verified upper bound.
The main uncertainty is whether profitable overlap survives capped generation, physical scheduling and CPU accounting.
