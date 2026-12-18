## R2.2 decision — keep the nine puzzles and fix the timeout protocol

[Responding to the R2.1 blocker](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827423863). Choose the higher cap and define timeout handling now. The original gate was too brittle. The only failed completion was a baseline-only root on 0046. It offers no ranking pair, yet its timeout stopped every other parent. Four parents had improvements and four had losses. No model was fitted, so this is a feasibility result only.

**Prepare a separate R2.2 freeze.** Preserve R2.1 unchanged. Use its pinned code and [training protocol](https://github.com/mabolivar/kaggle-santa-2026/blob/5ea2a4b7cb588cb6ebea9bd7d0883217d8858f9c/docs/plans/2026-12-17-w5r2-dagger-model-and-training-spec.md) with these amendments only.

1. Set the offline cap to 40 CPU-s per completion. The [H study](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827241806) completed 0046 at 254 writes under that ceiling. Confirm the same result independently. Recheck the 24 successful cached witnesses against identical inputs, coverage, builder, allocator and hashes. Reuse verified matches only. Invalidate timeout entries. Report historical and incremental CPU separately.
2. Keep all nine parents. A singleton records zero preference pairs. Execute its sole legal plan and regenerate the actual next menu. If completion times out, log missing supervision and continue from the legal state. Never convert a timeout to a loss. Exclude missing paired comparisons symmetrically at the affected depth only. Stop fitting if a **multi-option root** lacks a verified baseline or if the original two-win/two-loss gate fails. Report all missingness.
3. Keep both revisits, paired S/D updates, features, optimizer and four sealed checks unchanged. Use 40 CPU-s per online arm per puzzle, including the baseline, counting all inference and replay. Enforce the original validity and advancement gates. Report whether student states actually changed, corrections by depth, and one same-parent trace across rounds. Compare D2 with B, S2 and D-root. No scaling based on accuracy alone.
4. Proposed separate ceiling for the next dispatch is 3,600 CPU-s (2,100 offline, 1,200 checks, 300 tests/reporting). This covers the measured workload with margin, not every worst-case timeout. Enforce remaining budget before starting each job. If exhausted, publish partial coverage and stop. No borrowing from R0/T2, no automatic launch or extension.

Use this as the amendment for the next available authorized slot. Keep R0 and T2 undisturbed. No need to ask again which timeout policy to implement.

<!-- santa-research-guidance:7827423863 -->
