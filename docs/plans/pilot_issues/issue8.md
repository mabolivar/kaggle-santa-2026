#8 C — Measure conditional retry followed by LNS and isolate the M12 control [mabolivar] open
Close the [unmeasured comparison](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7812332098). The earlier retry and LNS results came from separate runs.

- [ ] Compare anchor and U7 with identical conditional width-96 retry followed by LNS. Log the exact program entering LNS and include construction in CPU.
- [ ] Keep M12 lookahead + LNS as a separate comparison against an equal-cost incumbent portfolio when inputs exist.
- [ ] Return paired verified lengths, failures, timing and sensitivity to the largest winning puzzle. Keep development and fresh confirmation separate.

Parallel pilot tracked in #1. Follow the [shared execution plan](https://github.com/mabolivar/kaggle-santa-2026/blob/docs/pulse-helper-enumeration/docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md) for scope, budgets, handoff and stopping rules.
