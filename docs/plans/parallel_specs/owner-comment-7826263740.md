## R2 directive — the model, training set and inference policy are fixed

[Controlling model specification](https://github.com/mabolivar/kaggle-santa-2026/blob/0a6fe1562f2fdb3da3832d0001fd806ecbf9c9f0/docs/plans/2026-12-17-w5r2-dagger-model-and-training-spec.md) · [Revised parallel handoff](https://github.com/mabolivar/kaggle-santa-2026/blob/0a6fe1562f2fdb3da3832d0001fd806ecbf9c9f0/docs/plans/2026-12-17-wave5-parallel-rollout-ranking-and-sharing-plan.md)

This supersedes the R instructions in [the earlier parallel dispatch](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7826177737) for new runs. Wave 5's certified Pulse experiment and H continue unchanged. If R already froze, preserve it and implement R2 fixtures only pending separate dispatch. No new budget.

**Model.** One shared linear scorer on 12 baseline-relative features per plan. Include distinct targets newly reachable in one operation and reuse of the same helper across demands. Score is an ordering preference. Baseline is zero. Only a strictly better-scoring legal plan can replace it. Two student decisions, then the unchanged builder. Compare against root-only use to isolate recovery.

**Training.** Nine development parents, three excluded debug parents, four sealed internal checks. Root labels come from matched, fully replayed builder completions. Fit the same initial model, then run two collection rounds. S follows the fixed builder. D visits its own successors with decreasing builder mixing. Recompute the menu and re-label at the actual state. Retain accumulated examples. Use within-state pairwise logistic loss with balanced parent weights. No inferred losers from timeouts or unqueried plans. No proof claims from rollout data. See §§2–6 for exact equations, sampling, optimizer, seeds, gates and fallbacks.

**Acceptance.** Publish the freeze SHA, data lineage, coefficients, one decision with contributions, a recovery trace if observed, raw paired physical results, CPU and failures. Report any blocker against the specification. No improvised architecture, threshold tuning or changes to frozen arms. The objective remains ≤136,746.

Two implementation details matter. Include covers in action identity because it affects recency. For the shared-helper fixture use targets 7 and 13 with 10 ± 3. The earlier 17 example was incorrect.
