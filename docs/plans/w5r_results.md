# R2.1 rollout-supervised DAgger: results (stopped at the round-0 gate)

Exploratory fit-only diagnostic. It cannot establish a portfolio score; the target stays 151,941 -> <=136,746.
Rollout labels are conditional on the unchanged builder and are not certificates.

## Outcome

The round-0 gate was not passed, so no fit, no rounds 1-2 and no checks were run. Per spec section 4 the sign table is published and the run stops before fitting. Nothing was tuned to rescue it.

The gate failed on its validity clause. Practice_0046 has a singleton root menu (m=1). Its root baseline Qroll (the full unchanged-builder completion) hit the 15 CPU-s per-completion cap and returned no label. Spec section 4 says "If any root lacks a valid baseline, block fitting." The sign counts alone were 4 parents improving and 4 worse, which would have passed the >=2 / >=2 thresholds. That statement is descriptive only.

## Commands and SHAs
- Code SHA ade7aa9; freeze manifest commit b5531c1 (docs/plans/w5r_manifest.json).
- Lane: `taskset -c 1`, OMP/NUMBA/OPENBLAS threads 1, PYTHONHASHSEED=0, PYTHONPATH=src.
- `python3 scripts/w5r_run.py fixtures` (27 tests pass: worked fixture, golden features, section 7 list).
- `python3 scripts/w5r_run.py profile --parents practice_0038|practice_0058` (debug parents only).
- `python3 scripts/w5r_run.py freeze`, then `python3 scripts/w5r_run.py collect-fit --stage round0`.
- Data: docs/plans/w5r_data/ (ledger.jsonl, qcache.jsonl, visits_r0.jsonl, round0_sign_table.json, scale.json, status_round0.json, witness/).

## Round-0 sign table (nine train parents)
| parent | menu size | baseline | alternatives queried | improves | worse |
|---|---|---|---|---|---|
| 0075 | 7 | 184 | 185, 184 | no | yes |
| 0158 | 7 | 221 | 213, 214 | yes | no |
| 0111 | 8 | 167 | 163, 164 | yes | no |
| 0094 | 8 | 129 | 132, 130 | no | yes |
| 0046 | 1 | timeout (15 s cap) | none (singleton) | - | - |
| 0059 | 8 | 135 | 136, 136 | no | yes |
| 0007 | 8 | 93 | 98, 94 | no | yes |
| 0060 | 7 | 238 | 237, 232 | yes | no |
| 0012 | 7 | 234 | 233, 228 | yes | no |

Coverage: 9 root visits, 9 distinct states, 25 completion attempts (24 verified, 1 timeout), 22 strict pairs available, 0 cache hits, 1 missing label, 0 ties counted as pairs. Raw rollouts found a strictly shorter verified program than the builder at 4 of 8 testable roots (savings 8, 4, 1, 5 and 6 instructions for 0158, 0111, 0060 and 0012 at the best queried alternative: 0158 -8, 0111 -4, 0060 -6, 0012 -6). This is a statement about the first two queried alternatives only.

## Feasibility result
- Measured Qroll cost on hard parents is 5-11.5 CPU-s per completion (user+sys), and a hard debug parent (0058) cost about 10-12 s. The spec estimated 4-8 s.
- 0046 exceeds the 15 s cap, so one train parent never yields a baseline label under the spec's caps.
- Round 0 alone used 199.9 CPU-s for 25 completions. Rounds 1-2 were estimated at 25-40 fresh completions each at ~8-11 s, which would have exceeded the 780 s train cap during round 2 even without the 0046 failure.

## Not done (skipped downstream, per spec)
No w0/S/D checkpoints, no same-parent trajectory comparison across rounds (round-0 row only), no recovery trace, no check-set arms (B, U, S2, D2, D-root), no advancement verdict. R2.1 does not advance: there is no D2-vs-B evidence.

## CPU ledger (docs/plans/w5r_data/ledger.jsonl)
fixtures 54.9 (includes 5.3 s conservative estimate for unledgered dev runs), train 199.9, checks 0, report < 1. Total about 255 of 1,200.
