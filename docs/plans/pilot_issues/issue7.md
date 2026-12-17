#7 G — Generate distinct arithmetic plans and test downstream value [mabolivar] open
Investigate candidate generation before reopening ranking. See [R4](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814630237).

- [ ] Mine training-only arithmetic motifs. Implement at most two bounded deterministic proposal families with executable recipes.
- [ ] Compare against split-beam at equal generation cost, deduplicate equivalent actions and track how many alter the first commitment.
- [ ] Separate deployable improvements from hindsight best-of-forks. Verify entire output programs at 48 slots.
- [ ] Preserve LLM-assisted generator discovery and evolutionary search as conditional extensions. Keep model calls out of solver inference.

Parallel pilot tracked in #1. Follow the [shared execution plan](https://github.com/mabolivar/kaggle-santa-2026/blob/docs/pulse-helper-enumeration/docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md) for scope, budgets, handoff and stopping rules.
