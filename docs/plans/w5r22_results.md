# R2.2 results (R2.1 base spec + owner amendment; dispatch santa-pr1-r22-rollout-v1)

Exploratory fit-only screen on four internal checks; no portfolio claim. Rollout labels are conditional on the unchanged builder.
Freeze: manifest 8698ae6, code SHA e68b3a2. Start 2026-12-18T02:36Z, finished about 02:50Z (core 1).

## CPU
Incremental R2.2 CPU: 458.6 of 3,600 (tests/report 0.6, offline 288.7 incl. cache verification 10.2, checks 169.3). Historical R2.1 CPU 254.8 is reported separately and not charged. No budget phase was reached.

## Amendment 1: cache and 0046
24 cached R2.1 witnesses re-verified (key recomputed from parent, prefix, commits, covers, ordered action and config; witness sha; check_program replay length; one spot recompute of 0007 matched in length and sha). The 0046 timeout entry was invalidated. The 0046 baseline completed freshly under the 40 s cap at 254 writes, matching the incumbent sha and H's 254.

## Gate
Round 0 on all nine parents: 4 parents improve (0158, 0111, 0060, 0012), 4 are worse, 0046 is a singleton (zero pairs). Multi-option baselines are all verified. Gate pass; w0 fitted on 22 pairs. Zero timeouts and zero missing labels anywhere.

## Coverage (visits, distinct states, strict pairs, ties, p wins, prevention corr., second-decision corr., fresh Qrolls, cache hits)
| round/arm | v | states | pairs | ties | p wins | prev | 2nd | fresh | hits |
|---|---|---|---|---|---|---|---|---|---|
| r0 shared | 9 | 9 | 22 | - | - | - | - | 1 | 24 |
| r1 S | 9 | 16 | 12 | 4 | 5 | 2 | 1 | 14 | 18 |
| r1 D | 9 | 16 | 12 | 4 | 5 | 2 | 1 | 2 | 30 |
| r2 S | 9 | 16 | 14 | 2 | 4 | 1 | 0 | 7 | 25 |
| r2 D | 9 | 16 | 13 | 3 | 5 | 2 | 3 | 9 | 23 |
Retention: 32 rows retained and 4 excluded per round (symmetric, at the affected depth). No recovery-after-mistake was observed.

## Did student states change?
Round 1: D executed the proposal on 2 of 9 parents, so the successor differed from S on 2. Round 2: D executed the proposal on 8 of 9, successors differed from S on 8. Between D's rounds 1 and 2 the executed root action changed on 6 parents although the proposal changed on only 1 (the mix rule, not the policy, drove most of that). Round-1 and round-2 queries on the same state mostly return identical lengths (cache hits).

## Same-parent trace (practice_0075), see docs/plans/w5r22_data/report_tables.md
Root is the same state in every round. Proposal index 3 in all rounds under every checkpoint; D executes it in rounds 1 and 2; the root comparison is a tie (184 vs 184) each time, so no pair. The depth-2 state for D differs from S's. Round 1 D second decision: proposal = baseline, challenger ties 184. Round 2 D proposed index 2 (tie, 184). The 0075 trajectory changed in D between rounds only at the second decision; no loss or win was found there.

## Coefficients (rounds 0 / S2 / D2)
Printed in report_tables.md. All 12 are small. In D2: length -0.088, direct +0.006, efficiency +0.116, setup -0.116, chained -0.096, existing_reuse +0.018, size -0.050, progress_cost -0.088. The four reachability features have zero weight because they were zero on every labelled pair (large values make one-operation reachability rare). S2 is similar (efficiency +0.084, setup -0.084, chained -0.087, size -0.081).

## Checks (raw replay lengths; all programs replay with check_program; B equals the incumbent sha on all four)
| parent | B | U (mean of 3) | S2 | D2 | D-root |
|---|---|---|---|---|---|
| 0120 | 144 | 150.3 | 146 | 146 | 146 |
| 0052 | 192 | 192.7 | 197 | 197 | 191 |
| 0048 | 117 | 114.7 | 115 | 115 | 113 |
| 0028 | 213 | 216.3 | 210 | 210 | 213 |

| arm vs B | W/T/L | sum(B-arm) | retained-savings sum | without largest win |
|---|---|---|---|---|
| D2 | 2/0/2 | -2 | 5 | 2 |
| S2 | 2/0/2 | -2 | 5 | 2 |
| D-root | 2/1/1 | +3 | 5 | 1 (signed sum without largest win: -0) |
| U mean | 1/0/3 | -2.3 | 2.3 | 0 |
D2 and S2 made identical decisions on all four checks (same chosen actions), so D2 vs S2 is a four-way tie. D-root vs D2: D-root is better by 3 on 0052, 2 on 0048, 3 on 0028... see the table: D-root is shorter than D2 on 0052 (191 vs 197), 0048 (113 vs 115) and longer on 0028 (213 vs 210). Online CPU per arm was far below 40 s. Note D2/D-root CPU figures are low partly because the in-process builder cache was shared with earlier arms.

## Verdict (spec section 7)
- Validity: all four comparisons replay without errors: pass.
- D2 beats B on at least two checks: yes (0048 and 0028).
- Aggregate raw savings positive after removing the largest win: no on the signed raw sum (-2 total, -5 after dropping the 0028 win). Only the retained-savings (min(B, arm)) view is positive (5, or 2 without the largest win).
- Aggregation claim (D2 beats S2 on changed-state evidence): no, they are identical on all four checks.
- Advancement: not met under the signed reading. Treat as better candidates/random-like selection rather than demonstrated selection or recovery: U (uniform) was also better than B on one parent, and the learned arms gain on two parents while losing 2-5 on two others. Four internal checks support no significance claim.
