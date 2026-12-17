#6 R8 — Recover register allocation losses on fixed arithmetic DAGs [mabolivar] open
Use already-exposed dev30 cases and R5 stress fixtures. See [R5](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814763459).

- [ ] Freeze and hash the reachable DAG and compare current orders with pressure-aware scheduling. Preserve dependencies, outputs and last-use overwrite semantics.
- [ ] Replay every program, measure peak live values, rebuilds and aggregate savings by puzzle. Report raw and conditional-retry baselines separately.
- [ ] Preserve the smallest counterexample. Report unknown when no fitting schedule is found within a cap.
- [ ] Gate exact scheduling and rematerialization on repeated opportunities.

Parallel pilot tracked in #1. Follow the [shared execution plan](https://github.com/mabolivar/kaggle-santa-2026/blob/docs/pulse-helper-enumeration/docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md) for scope, budgets, handoff and stopping rules.
