# Wave 5 addendum (2026-12-18), committed before any dev_eval outcome

This adds to `w5_manifest.json`, which stays unchanged. Each item gives the reason it was decided and what it was decided after.

## A. L bounded diagnostic: resume rule
- **Rule:** resume L for the bounded static vs DAgger diagnostic if T's exchange rows plus L's own rows give at least 10 strictly separating student states on at least 2 fit parents.
  - A state counts when some row's regret_hi is below another row's regret_lo, among EXACT or BOUNDED rows.
- **Disclosure:** this threshold was fixed AFTER reading T's summary counts, but before I recounted them.
- **Verified count:** 18 states (0038: 9, 0058: 6, 0106: 3) from T, plus 2 from L (0158, 0111). The rule is met.
- **Scope:** almost every EXACT row is conditional on one target (`group_fallback`). These are relaxed_group labels, not whole-puzzle proofs. L must keep that scope on every result.
- **Bounds:** at most 700 L CPU-s; fit parents only; seeds 0–2; β 1, 0.5 and 0; matched arms.

## B. G3 matched evaluation arm: root lookahead (R0)
- **Chosen after the fit-parent result.** On 0058 step 0, a GroupGenerator alternative completed by the builder gives 238 against the incumbent's 247. The best of 7 seeded restarts from the same root gives 245. Hindsight showed headroom on 0058 only: 0106 had 0 of 8 states and 0038 had 0 of 2.
- **Why no other arm.** There is no trained student, and G's joint chooser costs 84–163 CPU-s per hard parent. So the one arm evaluated is the deployable form of the only positive signal.
- **R0 (deployable, no teacher):**
  1. Take the GroupGenerator menu (integration head) at the root.
  2. Complete every plan with `w5_contract.Completion` and run `finish` (common allocator plus `check_program`).
  3. Output the shortest program.
  - Online CPU = propose + completions + finishes.
  - The baseline plan's completion is the incumbent, so R0 ≤ incumbent and raw = retained.
- **Control M (matched restarts on the real puzzle):**
  - j = 0: the deterministic `split_beam.construct(K=128)`, which is the incumbent.
  - Then `construct(K=128, seed=j)` for j = 1, 2, …
  - Each restart gets `schedule_squeeze` and `check_program`. Restarts continue until their cumulative CPU reaches R0's CPU, and the control's result is the minimum.
  - Also reported: the equal-count control, the first 1 + N restarts where N is the number of alternatives.
- **Parents:** dev_eval in frozen order: 0143, 0180, 0091, 0188, 0155, 0135, 0023, 0127.
  - Stop before a parent if the coordinator ledger plus the projected cost of that parent would exceed 1,020 CPU-s (1,200 less the 15% reserve).
  - Projected cost per parent is 2.2 × the mean of the R0 CPU measured on parents so far, or 120 s before the first.
- **Seeds:** R0 is deterministic. The control uses the single seed list above, so this is one paired run per parent. Seeds 1–2 of the manifest are not run, for budget.
- **Reported:** raw lengths, W/T/L per parent, total savings, largest-win sensitivity and all CPU.
  - Hindsight is reported apart.
  - Nothing is projected to the portfolio.
- **Lane:** coordinator, `taskset -c 0`, one thread.
