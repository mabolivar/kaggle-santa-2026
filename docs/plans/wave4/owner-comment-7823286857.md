## Wave 4 — target at least 10% off v19b

**151,941 → 136,746 or lower. Save at least 15,195 instructions across 1,000 valid programs.** This is the owner’s objective. Use experiment results to change the method. Only the owner can change the objective. Small gains, toy optima, model accuracy and runtime improvements are diagnostics.

[Orchestration and shared contract](https://github.com/mabolivar/kaggle-santa-2026/blob/6f7a8062efbc4d1f3b016cc7775e0d95955dab4d/docs/plans/2026-12-17-wave4-orchestration-plan.md) · [Frozen solver](https://github.com/mabolivar/kaggle-santa-2026/tree/2040f59fc6aca5abbece4ebcf3d24f6c7834238f) · [Pilot 3 complete](#issuecomment-7822478281)

| Plan | What must be established |
|---|---|
| [T · Exact Pulse teacher](https://github.com/mabolivar/kaggle-santa-2026/blob/6f7a8062efbc4d1f3b016cc7775e0d95955dab4d/docs/plans/2026-12-17-wave4-pulse-teacher-plan.md) | Can optimal recovery and rewind corrections survive full physical replay? |
| [L · DAgger and pairwise ranking](https://github.com/mabolivar/kaggle-santa-2026/blob/6f7a8062efbc4d1f3b016cc7775e0d95955dab4d/docs/plans/2026-12-17-wave4-dagger-ranking-plan.md) | Does correcting student-visited mistakes beat equal-budget static supervision? Does regret weighting help? |
| [J · Joint arithmetic construction](https://github.com/mabolivar/kaggle-santa-2026/blob/6f7a8062efbc4d1f3b016cc7775e0d95955dab4d/docs/plans/2026-12-17-wave4-joint-arithmetic-plan.md) | Can committing to shared arithmetic structures remove dozens of writes per affected puzzle? |

**Active handoff for the next owner dispatch.** Start all three implementations in parallel on fixtures. Gate model fitting on verified intervention evidence. Stop after the diagnostic screen. No fresh or reserved IDs, default changes, submission or automatic next wave. Earlier dispatch instructions below are historical.

### Copy-ready orchestrator prompt

> Execute Wave 4 once on owner dispatch. Read all four linked plans at the pinned docs commit. Branch wave4/integration from pilot3/integration @ 2040f59fc6aca5abbece4ebcf3d24f6c7834238f. Freeze the contract, parent splits, seeds, limits, comparison arms and ledger before results. Give each implementer an isolated worktree, its linked plan and the common contract. No reviewer agents. Start T, L and J in parallel. T certifies forced-action costs and recovery. L builds the masked student and tests aggregation on fixtures. J builds the shared-recipe pool and physical window replay. Join T and J on practice train. Demonstrate an actual verified full-program improvement from an intervention before releasing real L training. If blocked, document whether the problem is coverage, exactness, physical integration or insufficient savings. Preserve contrary findings. Do not redirect the wave to retries, extra seeds or minor tuning.
>
> Publish the starting protocol and a consolidated decision table here. Include replayable evidence, failed rows, costs, scope of proofs, overlap, the savings still required and the next discriminating experiment. No projection from c14. Distinguish an unsuccessful mechanism from an unsuccessful goal. Stop and report after the screen.
