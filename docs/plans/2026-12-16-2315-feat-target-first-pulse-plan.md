---
title: "Target-first and bidirectional Pulse experiments - Plan"
date: 2026-12-16
type: feat
topic: target-first-pulse
execution: code
artifact_contract: ce-unified-plan/v1
artifact_readiness: requirements-only
product_contract_source: ce-brainstorm
---

# Target-first and bidirectional Pulse experiments - Plan

## Goal Capsule

Determine whether searching backward from all targets, then meeting forward arithmetic prefixes, produces shorter verified programs or stronger proofs per CPU second. **Start with backward construction. Add joins on the same candidate set.** Test each strategy before deciding whether to keep it. A negative result applies to the tested formulation and budget.

This is a research brief for PR #1 following the [first plan](2026-12-16-2013-feat-santa-pulse-plan.md) and [implementation log](pulse-progress.md) at a5e1fb7. The [verifier](../../src/santa/verify.py) controls physical validity. Exactness remains an objective. No blocker for the synthetic experiments. Competition runs require local puzzle and baseline files.

## Product Contract

- R1. The constructor accepts a puzzle without a solution trace. Its first submitted candidate must be built from the starts and targets. Track missing candidates. Use v18 for external comparison and separately labeled warm starts only.
- R2. Retain an exact, unlimited-retention reference on finite tiny problems. On larger puzzles qualify every claim by recipe coverage, register model and budget. Keep verified upper bounds separate from proved exclusions.
- R3. Each strategy needs an on/off comparison with identical inputs, candidate generators where applicable, seeds and total compute. Record the cost of generating and indexing labels. Keep negative results.
- R4. Require physical allocation and full replay before counting any improvement. A failed schedule means unresolved. Never discard a valid incumbent. Leave default policies unchanged during research.

## What the first experiment establishes

Run `python scripts/pulse_backward_tiny.py` from the repo root. [The script](../../scripts/pulse_backward_tiny.py) uses only the standard library. The universe is 1–10, with one or two starts and one to three disjoint targets. All 5,430 minimum lengths in each of six modes agreed with an independent ordered-pair forward BFS.

| Mode | Backward expansions | What changed |
|---|---:|---|
| Backward iterative deepening | 70,687 | Mandatory-write bound and failed-budget memory |
| Ordered | 63,611 | Fewer residual demands first |
| Ordered + join | 51,274 | Match an entire demand set to one forward prefix of up to two writes |
| Ordered + join + bound | 17,200 | Use a complete table miss to cut when at most two writes remain |
| Same with failure memory off | 22,014 | Matched control for rollback |
| Same with rollback on | 21,780 | Bypass two reverse transitions that add no necessary progress |

The two-write exclusion reduced expansions by **66.5%** relative to positive joins alone. Rollback reduced expansions by **1.1%** against its own control. An expansion enters backward recipe generation. These counts omit preprocessing, sorting, failed lookups and BFS. They establish no wall-time speedup or competition gain. The script returns relaxed lengths, without physical witnesses. Its static prefix table is a first join experiment. A live two-frontier search is still open.

## Exact backward model

Let S be the starting values and D the outstanding values absent from S. Initially D = targets minus S. A reverse arc chooses a possible last write v in D and a legal recipe v = a op b. Its predecessor requires

`D' = (D − {v}) ∪ ({a,b} − S)`.

Charge **one instruction**. Base case D empty. With b writes remaining, |D| > b is impossible. This cost convention differs from U2, which counts paid helpers. Compare whole relaxed lengths as missing targets plus minimum helpers. Never add the original target count to the backward instruction count.

**Why it works.** In a shortest retained-value program, remove unused and duplicate writes. Its last useful write must produce some v in D. Both inputs and every other demand already exist before that write. Conversely a prefix satisfying D' permits appending the recipe. Enumerating every possible last demand and all its legal recipes is complete. Searching only the largest demand can fail. With start 4, targets {12,16} and limit 16, two writes suffice via 16 = 4×4 then 12 = 16−4. Forcing 16 as the last write fails at budget two because 12 cannot be produced from 4 alone. Keep this as a regression.

**Join rule.** One retained forward prefix must cover every residual requirement. For start 2, demand {1,4}, limit 10, both values individually cost one write but no one-write prefix covers both. Never union different prefix labels into a feasible state. A complete depth-j table missing D excludes only budgets ≤ j. Restricted tables may supply hits. A missed heuristic lookup cannot prove impossibility.

**Physical transfer.** Store the actual prefix and suffix recipes. Reconstruct in execution order, eliminate duplicates only with a valid dependency schedule, allocate, then replay. A whole-puzzle relaxed optimum transfers only when a verified physical witness matches it. For physical windows preserve historical coverage and the suffix live-in multiset under the existing renaming contract. The relaxed demand count is not a bound on simultaneously occupied physical slots for arbitrary programs.

## Strategy matrix

The elementary strategies below adapt [Lozano, Duque and Medaglia, 2016, §§4.1–4.3](https://doi.org/10.1287/trsc.2014.0582). That paper uses discretized resource levels and a shortcut test. Here the resource is remaining writes. These adaptations need their own validity arguments.

| Strategy | Evidence on this branch | Next comparison |
|---|---|---|
| Implicit enumeration | U2 exact forward helpers and tiny reverse reference | Same instances forward vs backward, then joined |
| Infeasibility and elementarity, ESP §4.1 | Arithmetic legality and mandatory counts | Reject repeated complete demand states on the active reverse path. A repeated integer alone is legal. For a fixed one-definition DAG reject cycles. |
| Resource-indexed bounds, ESP §4.2 | U2 failures, P3 shallow tables, tiny two-write exclusions | Precompute tight budgets 0, 1, 2 first. Compare positive joins alone with certified misses. Try depth 3 only after profiling. |
| Rollback, ESP §4.3 | Tiny two-step shortcut | Compare off/on with matched failure memory disabled. Try a one-arc shortcut when its predecessor demands are a subset of the two-arc result and the substitute is retained. |
| Dominance | Exact failed-state reuse | Test subset dominance at fixed starts and limit. If easier D1 ⊆ D2 was impossible with b writes, D2 is impossible with ≤ b. Do not transfer across different suffix constraints. |
| Completion, [Bolívar et al., §3.2](https://doi.org/10.1007/s11590-014-0742-x) | Existing backward methods complete small demands | Try early completions at intermediate depths. Compare fewest writes with low-live-range alternatives. Update U immediately on replay. |
| Queueing and best promise, §§3.3–3.4 | [P5](../../src/santa/p5_pulse_order.py) over target order | Transfer to reverse demand states. Compare DFS with pauses after 2 and 4 writes. Order by spent + admissible remaining cost, then heuristic completion estimate. |
| Opposite frontiers and joins, Cabrera et al. §§3.1–3.2 | Tiny static joins and [earlier analysis](../../report/bidirectional_pulse_analysis.md) | Compare static prefix tables, live direct joins, then bridges with one or two residual helpers. |
| Primal updates and search termination | Local improvements replayed | Measure first feasible time and best verified length over time. Queue drops and timeouts leave exclusions open. |
| Parallel search | Deferred in U8 | Reconsider after a serial variant wins. Hold total CPU fixed. |

**Rollback safety.** For D0 → D1 → D2 in reverse, if D0 ⊆ D2 any prefix serving D2 serves D0 already. Skip this detour. Its rejection depends on the path. Do not turn it into an unconditional failure for D1. The pilot disables failure caching in both rollback arms. For any later combination either prove cache safety or mark affected subtrees incomplete. The same caution applies to ancestor-dependent elementarity.

## What to try next

### First, target-first Pulse as a standalone policy

Use [backward demand](../../src/santa/backward_demand.py), [bd_search](../../src/santa/bd_mitm.py) and [bd_beam_bits](../../src/santa/bd_dist.py) as controls. They already decompose targets and complete residuals. Preserve a common recipe generator and completion routine for a controlled beam versus Pulse comparison. Test several choices of the last demand, sharing other targets, factors and small residuals. Rank by remaining demands and then estimated residual work. Restricting inverses, candidate demands or beam width is heuristic. Subtraction alone can admit nearly the entire value range as predecessors.

The first useful result is a complete, verified program from starts, even if it loses to v18. Report candidate coverage and compare at equal time with the existing backward constructors. Add the ESP experiments one at a time, then early completion and queueing. Preserve the full enumeration path on tiny instances.

### Second, forward prefixes and two-way joins

Use starts as the first forward pool. Build exact shallow tables by enumerating legal writes from each actual prefix. Avoid enumerating integers up to the puzzle limit as the tiny script does. Retain actual co-occurrence and witnesses. Example fixture F2 from the original plan has starts {2,3}, targets {10,12}, limit 60. Reverse 12 = 10+2, then 10 = 5+5. The prefix 5 = 2+3 completes a three-write program. Here a one-write prefix is enough because the reverse suffix has reduced both targets to one shared obligation.

Keep the reverse generator fixed while adding table hits, certified misses, a forward queue, then bounded bridges. Probe by the rarest requirement and check the entire label. For a bridge from a held pool A, missing obligations M = D − A cost at least |M| writes. With remaining bridge allowance r, call U2 with **r − |M|** helpers, free = goals = M, when nonnegative. This is a retained-value bridge for a fixed pair. Failure rules out only that pair under its contract. Track direct joins, unique verified improvements and bridge time separately.

### Evidence required to keep or pause a strategy

1. Match the tiny reference including subset and overwrite tests where applicable. Replay every physical candidate. Any false exclusion stops the affected proof path.
2. Screen the 37 dev30 IDs with one worker, seed 1 and a two-second soft wall budget per arm. Compare raw constructors first. If coverage is poor, use a prespecified longer equal budget for both arms and report timeouts. Count all index and completion costs. Report CPU, memory, missing rows, raw paired results and marginal savings against v18 separately.
3. Confirm promising comparisons with seeds 2 and 3 and the 85 weighted dev80 puzzles. Apply identical LNS budgets separately. Retain a score strategy for repeatable portfolio gains or a proof strategy for more certified decisions at matched cost. Defer a losing variant with its failure mode and revisit condition. No improvement on the tested neighborhood says nothing about other search directions.
4. Post the commit, command, seeds, result table and keep/defer decision in PR #1. Distinguish implemented, tested, inconclusive and deferred.

## On hold

- Full-scale exhaustive inverse enumeration, deeper tables and parallel workers pending the serial profile.
- Broad U4 shared-helper construction, new learned rankers and LNS tuning until direction and queue effects are isolated. Keep incidental sharing enabled in every arm.
- New modular abstractions, pattern databases, CP-SAT expansion, column generation and compiler work until the baseline experiments show which bottleneck matters.
- Another 1,000-puzzle proof run solely to refresh totals. Preserve the current v18 incumbent, U2 oracle and independent proof tests. Global exact Pulse remains an active research question.
