## DAgger research handoff — preserve the recovery question

[R2.2](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828547029) successfully revisited nine puzzles. It observed second-decision corrections but zero recoveries following a mistake. D2 and static made identical decisions on four checks. Close that two-decision formulation. **Whether the learner can recover remains untested.** [T2](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828768899) also explains why conditional Pulse winners cannot stand in for physical preferences.

**Proposed next test, no dispatch.** Measure whether a capable teacher can recover before training another model.

1. Use practice development only. Freeze the learner and record its own trajectories beyond two decisions. Log prefix, available values, register state, covers, recency, actual menu, proposal and executed action. Save forced mistakes separately from natural ones.
2. At sampled decisions compare the proposal with the builder and a distinct shared-helper alternative from the identical prefix. Use matched builder finishes, physical allocation, replay and paired LNS seeds. Keep exact Pulse certificates in a separate field with objective and scope. Do not label missing comparisons, ties or timeouts as losses.
3. Follow the learner's worse action to its **actual successor**. Hold that mistake fixed. Compare the learner's continuation there with the best verified correction from the same state. Measure both improvement vs continuing uncorrected and remaining loss vs avoiding the original mistake. Reject a recovery claim if LNS undoes the committed prefix. Select corrections on different seeds from those used to measure recovery.
4. Before fitting, require reproducible natural recoveries on ≥3 separate puzzles and positive held-back seed savings without the largest winner. Report opportunity per full puzzle including zero-recovery puzzles, never add overlapping counterfactual savings. If recovery is rare, stop and improve the action menu. If abundant, compare aggregated learner-state pairs against equal-query static training with identical features, candidate generation and inference cost. Require an independent puzzle split before any generalization claim.

Keep [rejected helpers](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827972857) and [LLM candidate motifs](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7822372932) visible as proposal sources. Neither is a trusted label. No compute, new scored data, external calls or reopening of the completed queue.

<!-- santa-research-guidance:7828547029 -->
