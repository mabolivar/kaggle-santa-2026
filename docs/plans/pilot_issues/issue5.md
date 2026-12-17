#5 D — Test standard DAgger against equal-budget static imitation [mabolivar] open
Use the [imitation reference implementation](https://imitation.readthedocs.io/en/latest/algorithms/dagger.html) to isolate the value of relabeling states reached by the student. The previous R3 probe never measured this effect. See [the correction](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7815217209).

- [ ] Build a small sequential environment with stable legal actions and a deterministic expert callable on learner states. Check expert labels at both extremes of the mixing schedule.
- [ ] Compare behavioral cloning, additional static labels and DAgger under identical expert query budgets for the latter two. Evaluate complete student trajectories without expert help.
- [ ] Record query cost, corrective regret, distribution shift, invalid actions, inference cost and verified physical length. Separate cheaper imitation from improving on the teacher.
- [ ] Only after a demonstrated opportunity, consider pairwise supervision, expert cost-to-go, exact Pulse labels or learning beyond an imperfect teacher.

Parallel pilot tracked in #1. Follow the [shared execution plan](https://github.com/mabolivar/kaggle-santa-2026/blob/docs/pulse-helper-enumeration/docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md) for scope, budgets, handoff and stopping rules.
