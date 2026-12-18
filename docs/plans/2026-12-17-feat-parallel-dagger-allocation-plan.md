---
title: Parallel pilots for DAgger, scheduling and arithmetic search - Plan
type: feat
date: 2026-12-17
---

# Parallel pilots for DAgger, scheduling and arithmetic search - Plan

## Orchestrator prompt

> Read this plan from PR #1. Freeze the shared manifest, then dispatch D, R8, G and C concurrently in separate worktrees at `2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e` on rank/integration. Give every worker its issue, the full plan and its quoted prompt. Publish the manifest and status in #1. Collect commits, commands, per-puzzle results and negative findings. Post one comparative table and stop before fresh confirmation, defaults or submissions. No additional reviewers needed.

The PR branch contains the plan. The [solver branch](https://github.com/mabolivar/kaggle-santa-2026/tree/2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e) contains the integrated code. The [previous pilot](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814915215) is finished. Its one-step probe left the effect of on-policy aggregation unmeasured. Do not restart that probe.

| Pilot | Owner | Exclusive file stem | Primary question |
|---|---|---|---|
| [D](https://github.com/mabolivar/kaggle-santa-2026/issues/5) | Imitation learning | santa_dagger_pilot | Does DAgger beat equal-budget static imitation? |
| [R8](https://github.com/mabolivar/kaggle-santa-2026/issues/6) | Scheduling | rank_schedule | Can the same graph execute with fewer rebuilds? |
| [G](https://github.com/mabolivar/kaggle-santa-2026/issues/7) | Generation | rank_generate | Do new plans change decisions and improve physical cost? |
| [C](https://github.com/mabolivar/kaggle-santa-2026/issues/8) | Controls | rank_pipeline | Which gains survive retry, LNS and CPU accounting? |

Each worker owns `src/santa/<stem>.py`, `scripts/<stem>.py`, `tests/test_<stem>.py` and `docs/plans/<stem>-results.md`. D may add isolated optional requirements. Keep generated weights and data in separate output directories. Only the coordinator edits shared manifests and PR summaries. No cross-worker code dependencies for this pilot.

## Coordinator setup

1. Reuse R0 input hashes and partitions from `docs/plans/rank_exchange/` and the original manifest where available. Freeze input hashes, subsets, seeds 0 and 1, solver SHA, hardware and exclusions before timing. Use 24 practice training puzzles for fitting and design and 12 practice validation puzzles for evaluation. R8 and C may use the previously exposed 37 dev30 IDs for diagnostics. Keep the 100 reserved IDs untouched. No scored training or tuning on validation.
2. Proposed pilot cap is 1,800 CPU seconds per worker including collection, fitting, verification and failed attempts. Profile on training data, freeze a balanced subset order and fit a complete small comparison inside the cap. Stop between complete pairs. Use one thread and isolated cores, interleave paired arms and serialize competing timed runs. Report actual CPU and wall time. If artifacts are missing, finish synthetic checks and identify blocked comparisons.
3. Reuse `rank_manifest` hashes and snapshots, `rank_baseline` controls and `verify.check_program`. Verify zero intervention reproduces control. Return commands, commit, hashes and rows with puzzle, split, seed, arm, state, graph, action, raw virtual and physical lengths, peak live count, rebuilds, retry decision, program entering LNS, final verified length, phase CPU and failures where applicable. Never silently convert an adapter failure to a tie.
4. Report verified totals, paired wins/ties/losses, savings after dropping the largest winning puzzle, and uncertainty resampling puzzles. Aggregate repeated forks by puzzle. Separate marginal portfolio savings from method comparisons. Label small or incomplete samples exploratory. No paid model calls, full runs, submissions, default changes or overwriting existing weights.

## D. Standard DAgger

> Build a small sequential Santa environment and compare behavioral cloning, equal-budget static data collection and standard DAgger. Test whether the evolving student reaches states where expert corrections help. Evaluate whole student trajectories without expert help.

Follow [imitation DAgger](https://imitation.readthedocs.io/en/latest/algorithms/dagger.html) and [Ross et al., Algorithm 3.1](https://arxiv.org/pdf/1011.0686). Prefer the library in an isolated pinned environment. If incompatible, document the failure and test a local equivalent of the collection loop. Keep the old π7 implementation as historical context.

### Environment and expert

- One episode builds one puzzle. Initially expose two legal actions, the cheapest remaining target by narrow price and its distinct runner-up, each with a deterministic split-beam plan from the same pool. Commit the selected plan, then regenerate. Execute mandatory singleton actions automatically and exclude them from decision statistics. Surface construction failures. No invalid padded slots.
- Freeze candidate order, tie-breaking, normalization and a fixed observation with immediate writes, overlap, sizes, remaining count and pool pressure. Keep full state in the simulator. Report observed feature collisions. Never expose future rollout costs to the student.
- Force each action from the identical snapshot and finish with the same frozen builder and allocator. Prefer the smaller verified length, breaking ties toward the anchor. Cache by full state, candidates and continuation settings. This rollout expert supplies action labels. Its costs are empirical.
- Profile one training episode. If full continuations exceed the cap, reduce the sample or freeze a bounded horizon and terminal estimator for all arms. Check the proxy against a small full-completion sample. If expert labels are unreliable, stop and report coverage.
- Test deterministic reset, divergence followed by expert relabeling, legal actions, termination and beta endpoints. At beta zero execute the student and store the expert label even on disagreements. At beta one execute and store the expert action. Test a deliberately disagreeing student.

### Isolate aggregation

1. Train a common one-shot behavioral cloning checkpoint on initial demonstrations. Report it alongside the unmodified anchor and direct expert on an affordable subset.
2. Clone that checkpoint and dataset into Static and DAgger. Use two additional rounds with beta 0.5 then 0.0. Both aggregate labels and refit after each round. Static always collects with the original frozen student. DAgger collects with the latest fitted student. Use the same expert mixing schedule, seeds, puzzle ordering, observation, architecture, number of updates and expert-label quota. The first collection round should agree under identical randomness. The second can diverge.
3. Match nontrivial expert labels per round. Report unique states, repeated labels, cache hits and teacher CPU separately. Compare state divergence after the first differing action, expert disagreements, corrective regret, verified lengths and student inference cost. Evaluate the student alone at beta zero without expert queries.
4. Advance aggregation only if it beats Static on validation at comparable online cost with positive savings after removing the largest win. Identical visited states make the aggregation test inconclusive. Report faster approximation of a costly expert separately from beating that expert. Do not apply the old static R3 gate to block this experiment.

## R8. Allocation on frozen arithmetic graphs

> Isolate scheduling from construction. Freeze reachable definitions, compare a pressure-aware schedule with current orders and replay the full program in 48 slots. Keep pool-width changes outside the scheduling comparison.

- Use `rank_physical.peak_live`, `realise_orders`, `squeeze_report` and `virtual_registers.squeeze`. Start with dev30 anchors and U7 graphs plus practice_0135 U7, practice_0002/0003 anchors and available R5/R3 stress forks. Reconstruct pre-allocation definitions from snapshots or deterministic reruns. A physical program alone may have lost the original DAG. Hash graphs and deduplicate forks.
- Hold recipes, dependencies, starts, outputs and overwrite semantics fixed. Prioritize ready operations that retire final uses and reduce peak live values. Preserve the existing fallback. Test repeated operands, last-use overwrites, targets consumed later and occupancy of 47, 48 and 49 slots.
- Compare against the same-DAG allocator, conditional retry and strongest anchor separately. For practice_0135 the numbers 308 virtual, 378 allocated, 320 retry and 313 anchor imply savings ceilings of 70, 12 and 5. A failed heuristic cannot certify impossibility.
- Advance if multiple puzzles improve after retry at matched cost. If pressure persists, propose bounded exact topological search before fallback. Distinguish a certified no-rebuild miss from unknown and from allowing recomputation. Reserve exact scheduling and rematerialization for a later decision.

## G. Alternative arithmetic generators

> Find a generator that changes the committed action on real training snapshots. Implement at most two deterministic proposal families, then measure whether their local savings survive a full construction. Do not wait for the DAgger worker.

- Use `split_beam_la.plan_alts` and `pulse_sbalt.alternatives` with the U7 anchor preserved. Inspect training-only verified DAGs for reused intermediate values, downstream target count and construction cost. Generate candidates from target differences or shared quotient/remainder patterns. Check against the M12 shared-helper implementation and document the specific new coverage.
- Require self-contained recipes from the frozen pool, positive bounded integers, exact division and no cyclic imports. Test a shared derivation with a locally longer first action, equal value sets with different recipes and a target reused as an intermediate. Deduplicate by new values for the local objective and preserve distinct recipe witnesses for allocation.
- Freeze nalt=8 and window=3. Compare current generation with each new family using identical selection, pool and continuation. Charge generation and verification. Report coverage, unique committed actions, selection frequency, virtual savings, physical reversals and full-program length. A hindsight minimum across forks is diagnostic only.
- Advance a generator if it changes decisions on at least five distinct training puzzles and verified validation savings survive dropping the largest win at equal cost. If novelty is low, record missing motifs. If novelty is high but value is low, identify the first downstream loss. Do not train a ranker here.

## C. Conditional retry and downstream search

> Close the missing comparison from U7. Run conditional width retry followed by identical local search on both arms. Preserve the exact inputs and outputs of each stage. Keep the M12 control comparison separate.

- Use `rank_baseline.run_control`, `pulse_sbalt.construct_alt` and the existing value-set LNS. Compare anchor nalt=1 with U7 exact nalt=8, window=3. Build pool 128. Only after a non-exact allocation try pool 96, keeping the shorter valid result. Apply this to each arm independently. Always trying both widths is a separate control.
- Test an exact first fit, triggered retry, failed retry, worse retry and ties. Verify the hash entering LNS matches the selected program. Report both arms before retry, after retry and after 10 seconds of LNS for each paired seed. Preserve a valid fallback. Record actual CPU and wall time. Run a predeclared matched-total-CPU comparison that gives cheaper construction the remaining budget for LNS. Keep identical-LNS and equal-total-cost results distinct.
- Use dev30 as the first diagnostic. If the cap prevents all 37 pairs, predeclare a representative subset and include all selected IDs in reporting. If capacity remains, screen M12 `construct_la` at K=128 followed by LNS against two incumbent LNS seeds at equal total CPU on exposed IDs with verified incumbents. If artifacts or budget are missing, report that secondary comparison as pending.
- Recommend fresh confirmation only for a consistent verified gain against the strongest cost-matched control. No fresh set is consumed here.

## Coordinator decision and research backlog

Publish one table in PR #1 with rows D, R8, G and C. Include denominators, primary comparator, verified delta, CPU, missing rows, largest win and loss, evidence limitations, branch SHA and advance/defer decision. Keep raw comparisons and incremental savings over the frozen incumbent portfolio separate. Do not sum savings on overlapping IDs. Test combined branches only after independent results and an explicit follow-up decision.

| Finding | Conditional next experiment |
|---|---|
| DAgger reaches useful new states | Compare action cloning with regret-weighted pairwise ranking on identical states. Then isolate [AggreVaTe](https://arxiv.org/abs/1406.5979) expert cost-to-go and [LOLS](https://proceedings.mlr.press/v37/changb15.html) learner continuations. |
| Expert is costly or frequently uncertain | Test Pulse interval preferences only in matching scopes, improve upper bounds and measure informative corrections per CPU second. |
| New generators expose distinct useful plans | Compare controlled generator combinations, then consider reviewed LLM-generated algorithms and evolutionary search on training puzzles only. |
| R8 leaves expensive rebuilds | Test exact fixed-DAG scheduling and then rematerialization separately. |
| C indicates repeatable savings | Freeze a matched-cost fresh-ID protocol before any new scored evaluation. |

These are backlog items. No R7 restart, global Pulse tuning, autonomous generator evolution or submissions in this dispatch.
