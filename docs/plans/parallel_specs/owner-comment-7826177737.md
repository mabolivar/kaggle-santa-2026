## Parallel dispatch ready — keep Wave 5 running unchanged

[Implementation plan, gates and worker instructions](https://github.com/mabolivar/kaggle-santa-2026/blob/3a395d52d78184cb6ff263b78e41d3608dec7880/docs/plans/2026-12-17-wave5-parallel-rollout-ranking-and-sharing-plan.md) · [G1 evidence](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7826105465)

On owner dispatch, fork two isolated worktrees from `46f1a477c271db27ea21fa43ffcd9932d56b6846`. No waiting for G2. Preserve all Wave 5 gates and resources.

* **R — rollout preferences.** Can we learn when to make a single departure from the builder? Compare sampled plans from the same state using verified physical completions. Test static vs student-collected pairwise ranking with no online teacher. The 247 → 238 hindsight example is debug-only. Keep rollout preferences separate from exact labels.
* **H — longer shared plans.** Test whether the six-write cutoff prevents reuse. Compare a joint plan with its own six-write prefix, independent recipes and the unchanged builder. Check whether both targets actually consume the helper after allocation.

Use only the Wave 5 fit subset, with the three pilot parents for debug only. Freeze per-lane splits and costs first. Proposed caps are 1,200 CPU-s per lane on spare isolated capacity only. If busy, implement fixtures now and queue timed work. No reviewer agents, merges, default changes or submissions. Publish paired results here, then stop. The objective remains **151,941 → ≤136,746**. No projection from this diagnostic.
