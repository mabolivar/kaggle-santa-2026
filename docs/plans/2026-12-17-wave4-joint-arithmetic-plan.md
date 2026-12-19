# J • Joint arithmetic construction and replayable repairs

[Shared contract, owner goal and gates](2026-12-17-wave4-orchestration-plan.md) · [G2 findings](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7822372932) · [Earlier local pricing problem](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814915215)

> Build w4_joint to discover groups of targets that become cheaper together. Export first actions for L and bounded snapshots for T. Independently test joint selection before any learning. The previous G2 screen did not establish the value of shared residuals with joint commitments.

## J1. Find the available savings

- Replay frozen programs, assign a new version to every register write, and record input dependencies, last uses and the first time each target is seen. Count total writes minus distinct computed non-start values as the maximum removable repeats if all distinct values are preserved. Report distribution and score mass by length and target count. This is not a lower bound on a different DAG.
- On practice train, sample up to two deterministic windows per parent. Start with a suffix and one contiguous region spanning 4–10 writes with at least two demands when available. Freeze selection by eligibility and prefix order, independent of outcomes. Report parents with no eligible window. After the small diagnostic, test groups of 2–4 demands with a common intermediate. Keep larger windows for a separate decision.
- Entry includes actual slots and goals seen before the window. Exit must preserve every slot read by the untouched suffix before its next overwrite, and cover all targets neither seen before nor produced by the fixed suffix. A target can have been transient. Include exact boundary placement or explicitly rewrite and validate every affected suffix read. Count all reconstruction and relocation instructions. Reject unsupported cases. Start with identical live-out slots.

## J2. Generate and select joint recipes

1. Reuse legal witness checks in src/santa/pilot3_generators.py and inspect rank_generate. Always include the original feasible window. Reverse-enumerate t = q × b ± r for held or cheaply buildable b, using floor/ceil quotients, and differences t = h ± d from existing values or another demand. Respect positive intermediates, exact division, ordered operands and value limits. Handle zero remainder as a direct product. Enforce limits at every intermediate.
2. Index repeated residuals, quotients and factors across demands. Retain some individually expensive recipes sharing an intermediate with another target. Freeze a deterministic cap, initially up to eight alternatives per demand including the original, reserving two slots for shared alternatives where possible. Log discarded counts. Example with starts {1,10}, goals {13,17} and limit 20 allows the shared value 3 via 2 = 1+1, 3 = 2+1, followed by 10+3 and 10−3. This tests sharing and signs without assuming this is the only optimum.
3. For each tiny group enumerate recipe tuples. Merge identical compatible definitions, require all dependencies to be reachable from the entry, reject cycles and incompatible definitions, and topologically order the chosen graph. Count shared nodes once in the virtual union. Preserve the original versioned program as fallback even if it recomputes a value. Cross-check branch-and-bound against plain Cartesian enumeration before using pruning. A virtual optimum is limited to this pool and objective.
4. Export only ready writes with both operands present to L, recomputing eligibility after each decision. Preserve plan identities internally to avoid charging a shared helper without completing its dependent targets. For the deterministic joint arm commit the compatible group together. Include the same baseline fallback in every arm.
5. Allocate to physical registers with the frozen common allocator and replay the entire puzzle with check_program. Evaluate several feasible unions within the cap when the cheapest virtual one incurs rebuilds. Record virtual writes, allocated writes, register peak, rebuilds, rejected splices, and final length after matched LNS. No projected saving counts until verified.

## J3. Separate generation from selection

| Arm | Candidate pool | Selection |
|---|---|---|
| B | Original | Frozen baseline |
| I | Expanded | Cheapest per demand, then merge compatible overlap |
| J | Same as I | Joint compatible tuple |
| T | Full tiny residual when tractable | Certified reference, scope shown |

Compare I vs B for generation, J vs I for coordination and J vs T in the same relaxed scope for missing recipes. On tiny cases also measure whether any globally optimal first write is offered. Log the original pool separately if selections differ. A negative gain despite virtual compression calls for tracing allocation and suffix costs. Missing cheap witnesses calls for new decompositions. Little headroom even under T calls for different groups or wider subproblems.

## J4. Tests and evidence

Test shared-helper savings against independently selected recipes, cyclic dependencies, repeated values in different slots, lost transient targets, destructive overwrites, exact division, invalid values, identical boundaries, overlapping repairs, interrupted enumeration and fallback. Require unchanged full replay for an identity splice. Apply accepted edits sequentially with refreshed snapshots and recompute the whole length. Never add estimates from overlapping windows.

Deliver scripts/w4_joint.py with audit, enumerate, export and replay modes, tests/test_w4_joint.py, candidate and state JSONL, verified before/after programs and docs/plans/w4_joint-results.md. Show at least one full trace or a minimal obstruction, paired per-parent evidence, coverage limitations and the volume of savings still required for 136,746. No retuning G2 partner thresholds or scheduler defaults.
