# Night lane B: R0 incremental value against the actual portfolio (14 exposed c14 IDs)

Dispatch santa-pr1-night-B-v1. Directive: owner comment 7828480577 §B, read with the R0 decision 7828392744; final-report additions from director comment 7829594963.
Protocol frozen at `96f1873` (docs/plans/night/B_manifest.json) before any c14 pair. Runner `scripts/night_b_r0_portfolio.py` imports the w6 R0 logic unchanged (w6_r0_confirm.py `df667b5c`, w5_g3_root.py `0676581b`, every src/santa hash identical to the w6 freeze). Frozen report `scripts/night_b_report.py`; post-freeze supplementary arithmetic `scripts/night_b_supplement.py` (no compute, no protocol change).

## Compact final table

| item | value |
|---|---|
| IDs / seeds | 14 exposed c14 IDs (pilot3 c14_order) × seeds 0 (primary) and 1 (secondary) |
| pairs run / valid | 28 / 28 (seed 0: 14/14, seed 1: 14/14) |
| failures (arm retained v19b) | 0 |
| LNS timing flags | 0 (process CPU 29.83–30.00 s in all 56 calls) |
| R0 ceiling bound | never (all eligible; slowest R0 102.2 s on 0357) |
| winners persisted | 38 programs < v19b (23 < best pre-existing), 38/38 re-replayed OK → docs/plans/night/B_winners.jsonl |
| **ledger total** | **5,159.6 of 9,000 CPU-s** (launch limit 8,100 never approached) |
| ... tests + baseline + report | 27.0 + 0.3 + 0.9 |
| ... eval process | 5,131.5 (R0 construction computed 731.6, control restarts 2,722.7, value_lns 56 × 30 s 1,704.1, setup/hash/tails rest) |
| governing (seed 0, post-LNS, incremental vs v19b) | +22; **+12 without largest (0494 +10)**; +6 without top two |
| decision | **ADVANCE as a scoring component (proposal only)** |
| next bottleneck | magnitude (see denominators below: about 1% on this exposed subset, a relative-size statement only, not a portfolio estimate), then seed variance (3 of 4 seed-0 R0-added IDs repeat in seed 1) |

## Denominators (seed 0, post-LNS, kept separate)

| quantity | saving | denominator | share |
|---|---|---|---|
| raw control − R0 | +29 | matched-control total 2,329 (R0 total 2,300) | 1.25% |
| incremental vs v19b | +22 | v19b total 2,331 | 0.94% |
| unique incremental over best pre-existing | +20 | best pre-existing total 2,311 | 0.87% |

The objective needs 15,195 of 151,941 (10%). These shares describe relative size on 14 exposed IDs only. They are not a portfolio estimate, and no extrapolation is made.

Artifacts: rows `docs/plans/night/B_eval/rows.jsonl`, programs `B_eval/programs.jsonl` (every valid arm, pre/post, length, full sha256), R0 cache `B_eval/r0_cache.jsonl`, baseline replays `B_baseline.json`, winners `B_winners.jsonl`, tables `B_tables.md/json`, supplement `B_supplement.md`, ledger `B_ledger.jsonl`, smoke test `B_test/`.

## (a) Method advantage vs best available combination (14 exposed rows, from the 2,311 best pre-existing subtotal)

Best pre-existing subtotal over the 14 exposed IDs: 2311 (v19b 2331; banked rows -20).

| seed | pairs present / valid | R0 alone | restarts alone | method advantage (R0 - restarts) | either arm (subtotal) | R0 after restarts | IDs where R0 adds | signed raw ctl-R0 post (sum) |
|---|---|---|---|---|---|---|---|---|
| 0 | 14/14 | 27 | 7 | +20 | 28 (2283) | 21 | 0494 (+7), 0447 (+6), 0996 (+4), 0516 (+4) | +29 |
| 1 | 14/14 | 32 | 10 | +22 | 33 (2278) | 23 | 0494 (+3), 0751 (+3), 0968 (+2), 0447 (+9), 0759 (+2), 0996 (+3), 0275 (+1) | +33 |

Seed-0 R0-after-restarts IDs repeating in seed 1: ['0494', '0447', '0996'] (of ['0494', '0447', '0996', '0516']); seed-1-only: ['0751', '0968', '0759', '0275']

Seed 0: R0 alone saves 27, restarts alone 7 → net method advantage +20. Best verified row from either arm saves 28 (2,283); the restart wins 0751 by 1 (227 vs R0 228). R0 added after restarts contributes 21, on 0494, 0447, 0996, 0516. These reproduce the director's numbers exactly.

## (b) Seed 1 (secondary, never governing)

Seed 1 signed result: incremental vs v19b post-LNS **+24** (+12 without largest 0447 +12; +9 without top two); unique incremental over best pre-existing +22 (+13 / +10); raw control − R0 post-LNS +33; losses: 0938 −1, 0516 −1 (and 0947 −5 raw, 0 incremental since both arms ≥ v19b).
Of the four seed-0 R0-after-restarts IDs, **0494, 0447 and 0996 repeat** in seed 1; **0516 does not** (seed 1: R0 170, control 169). Seed 1 adds 0751, 0968, 0759, 0275.

## (c) Report vs hand table

The frozen report script and the coordinator/director hand tables agree on every quantity. The only discrepancy was in my own interim message: 0968 seed 0 is **+1** by the frozen formula (R0 178 < v19b 179, control 179), not 0. Its 178 equals the banked row, so its unique incremental is 0. Seed-0 governing sums: +22 / +12 / +6; unique-incremental view: +20 / +13 / +7.

## Frozen decision tables (output of scripts/night_b_report.py)

### Seed 0 (PRIMARY)

| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | scored_0357 | 253 | 248 | R0 | 102.2 | 253 | 253 | 252 | 251 | -1 | +0 | -1 | 0 | 0 | +0 | yes |
| 1 | scored_0494 | 244 | 238 | control | 69.4 | 236 | 243 | 231 | 241 | +10 | +7 | +10 | 7 | 0 | +7 | yes |
| 2 | scored_0751 | 236 | 232 | R0 | 65.2 | 232 | 229 | 228 | 227 | -1 | -3 | -1 | 4 | 5 | -1 | yes |
| 3 | scored_0968 | 179 | 178 | control | 47.4 | 179 | 180 | 178 | 179 | +1 | +0 | +1 | 0 | 0 | +0 | yes |
| 4 | scored_0447 | 250 | 247 | R0 | 85.3 | 241 | 250 | 239 | 245 | +6 | +9 | +6 | 8 | 2 | +6 | yes |
| 5 | scored_0759 | 212 | 212 | control | 73.7 | 216 | 217 | 214 | 215 | +1 | +0 | +0 | 0 | 0 | +0 | yes |
| 6 | scored_0938 | 131 | 130 | R0 | 48.1 | 140 | 147 | 131 | 130 | -1 | +0 | -1 | 0 | 0 | +0 | yes |
| 7 | scored_0021 | 39 | 39 | control | 1.7 | 45 | 47 | 41 | 40 | -1 | +0 | +0 | 0 | 0 | +0 | yes |
| 8 | scored_0864 | 195 | 195 | R0 | 57.3 | 202 | 201 | 199 | 198 | -1 | +0 | +0 | 0 | 0 | +0 | yes |
| 9 | scored_0996 | 136 | 136 | control | 49.3 | 145 | 148 | 132 | 141 | +9 | +0 | +4 | 4 | 0 | +4 | yes |
| 10 | scored_0275 | 160 | 160 | R0 | 47.1 | 162 | 165 | 160 | 162 | +2 | +0 | +0 | 0 | 0 | +0 | yes |
| 11 | scored_0492 | 32 | 32 | control | 0.9 | 36 | 36 | 33 | 33 | +0 | +0 | +0 | 0 | 0 | +0 | yes |
| 12 | scored_0516 | 174 | 174 | R0 | 65.8 | 176 | 175 | 170 | 174 | +4 | +0 | +4 | 4 | 0 | +4 | yes |
| 13 | scored_0947 | 90 | 90 | control | 18.1 | 104 | 102 | 92 | 93 | +1 | +0 | +0 | 0 | 0 | +0 | yes |

### Seed 1 (secondary, not governing)

| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | scored_0357 | 253 | 248 | R0 | 102.2 | 253 | 253 | 251 | 251 | +0 | +0 | +0 | 0 | 0 | +0 | yes |
| 1 | scored_0494 | 244 | 238 | control | 69.4 | 236 | 241 | 230 | 233 | +3 | +5 | +3 | 8 | 5 | +3 | yes |
| 2 | scored_0751 | 236 | 232 | R0 | 65.2 | 232 | 235 | 229 | 232 | +3 | +3 | +3 | 3 | 0 | +3 | yes |
| 3 | scored_0968 | 179 | 178 | control | 47.4 | 179 | 179 | 176 | 178 | +2 | +0 | +2 | 2 | 0 | +2 | yes |
| 4 | scored_0447 | 250 | 247 | R0 | 85.3 | 241 | 254 | 238 | 250 | +12 | +9 | +12 | 9 | 0 | +9 | yes |
| 5 | scored_0759 | 212 | 212 | control | 73.7 | 216 | 217 | 210 | 216 | +6 | +0 | +2 | 2 | 0 | +2 | yes |
| 6 | scored_0938 | 131 | 130 | R0 | 48.1 | 140 | 147 | 132 | 130 | -2 | +0 | -1 | 0 | 0 | +0 | yes |
| 7 | scored_0021 | 39 | 39 | control | 1.7 | 45 | 48 | 39 | 39 | +0 | +0 | +0 | 0 | 0 | +0 | yes |
| 8 | scored_0864 | 195 | 195 | R0 | 57.3 | 202 | 202 | 200 | 200 | +0 | +0 | +0 | 0 | 0 | +0 | yes |
| 9 | scored_0996 | 136 | 136 | control | 49.3 | 145 | 150 | 133 | 147 | +14 | +0 | +3 | 3 | 0 | +3 | yes |
| 10 | scored_0275 | 160 | 160 | R0 | 47.1 | 162 | 162 | 159 | 160 | +1 | +0 | +1 | 1 | 0 | +1 | yes |
| 11 | scored_0492 | 32 | 32 | control | 0.9 | 36 | 35 | 33 | 33 | +0 | +0 | +0 | 0 | 0 | +0 | yes |
| 12 | scored_0516 | 174 | 174 | R0 | 65.8 | 176 | 173 | 170 | 169 | -1 | -1 | -1 | 4 | 5 | -1 | yes |
| 13 | scored_0947 | 90 | 90 | control | 18.1 | 104 | 103 | 95 | 90 | -5 | +0 | +0 | 0 | 0 | +0 | yes |

### Seed-0 aggregates

| quantity | sum | without largest | without top two |
|---|---|---|---|
| incremental vs v19b, post-LNS (GOVERNING) | +22 | +12 (dropped [10]) | +6 (dropped [10, 6]) |
| incremental vs v19b, pre-LNS | +13 | +4 (dropped [9]) | -3 (dropped [9, 7]) |
| raw control - R0, post-LNS | +29 | +19 (dropped [10]) | +10 (dropped [10, 9]) |
| raw control - R0, pre-LNS | +26 | +17 (dropped [9]) | +10 (dropped [9, 7]) |
| unique incremental over best pre-existing, post-LNS | +20 | +13 (dropped [7]) | +7 (dropped [7, 6]) |
| R0 unique savings over best pre-existing, post-LNS | +27 | +19 (dropped [8]) | +12 (dropped [8, 7]) |
| control unique savings over best pre-existing, post-LNS | +7 | +2 (dropped [5]) | +0 (dropped [5, 2]) |

Seed-0 incremental W/T/L post-LNS: 5/6/3 (wins ['scored_0494', 'scored_0968', 'scored_0447', 'scored_0996', 'scored_0516'], losses ['scored_0357', 'scored_0751', 'scored_0938'])

### Failures (arm retained v19b; block advancement if seed 0)

none

Missing seed-0 pairs: none

### Frozen decision rule

- all 14 seed-0 pairs present and valid: **True** (14 valid, 0 missing)
- seed-0 incremental post-LNS without the largest winner > 0: **True** (+12)

**Verdict: ADVANCE as a scoring component**

### Six banked rows (compared separately; old wins never count as new)

| ID | v19b | banked | R0 post s0 | ctl post s0 | R0 vs banked | ctl vs banked |
|---|---|---|---|---|---|---|
| scored_0357 | 253 | 248 | 252 | 251 | -4 | -3 |
| scored_0494 | 244 | 238 | 231 | 241 | +7 | -3 |
| scored_0751 | 236 | 232 | 228 | 227 | +4 | +5 |
| scored_0968 | 179 | 178 | 178 | 179 | +0 | -1 |
| scored_0447 | 250 | 247 | 239 | 245 | +8 | +2 |
| scored_0938 | 131 | 130 | 131 | 130 | -1 | +0 |

### Winners persisted: 38 programs shorter than v19b, 23 shorter than the best pre-existing row, replay ok 38/38 -> docs/plans/night/B_winners.jsonl

Exposed-subset arithmetic only (not a method effect, not a portfolio verification):
- v19b sum over these IDs: 2331; best pre-existing: 2311; best verified incl. this lane (any arm/seed): 2275
| ID | best pre-existing | best now | source |
|---|---|---|---|
| scored_0357 | 248 | 248 | pre-existing |
| scored_0494 | 238 | 230 | R0 s1 post |
| scored_0751 | 232 | 227 | control s0 post |
| scored_0968 | 178 | 176 | R0 s1 post |
| scored_0447 | 247 | 238 | R0 s1 post |
| scored_0759 | 212 | 210 | R0 s1 post |
| scored_0938 | 130 | 130 | control s0 post |
| scored_0021 | 39 | 39 | pre-existing |
| scored_0864 | 195 | 195 | pre-existing |
| scored_0996 | 136 | 132 | R0 s0 post |
| scored_0275 | 160 | 159 | R0 s1 post |
| scored_0492 | 32 | 32 | pre-existing |
| scored_0516 | 174 | 169 | control s1 post |
| scored_0947 | 90 | 90 | pre-existing |

## (d) Claims and scope

- **This is an exposed-subset result, not a practice screen and not a portfolio verification.** The pass supports a *proposal* to use R0 as a scoring component; it authorizes nothing by itself.
- No extrapolation from these 14 exposed IDs; no full-portfolio replay; no submission; v19b and submissions/ untouched; no solver default changed; no reruns, no new IDs.
- The exposed-subset best-verified arithmetic (2,311 → 2,275 using any arm/seed) is a best-of selection over 4 runs per ID and is **not** a method effect; it is listed only so wins are persisted with provenance.
- Old wins never count as new: unique savings use min(v19b, banked row) per ID; the six banked rows are compared separately above (R0 seed 0 beats the banked row on 0494 +7, 0751 +4, 0447 +8; ties 0968; loses 0357 −4, 0938 −1).
- Arm order follows the unchanged pair-index parity; with 14 IDs each ID kept the same order in both seeds (stated in the manifest).

## Disclosures

- 0938: the "best now" table lists "control s0 post" at 130, which only ties the banked 130. It is not a new win (the report's min() picks the first tie).
- Freeze ordering: the freeze `96f1873` was committed and pushed before launch. The freeze message to the coordinator went out just after the eval process started, before any pair outcome existed.
- Unledgered CPU: ad-hoc inline Python (manifest build, hashing, aggregate arithmetic, git) was not charged. The estimate is < 10 CPU-s. The ledger total of 5,159.6 is a lower bound to within that amount (still far under 8,100).
- `docs/plans/night/owner-comment-7827850170.md` (lane P's directive copy, placed by the coordinator) was swept into this branch's final commit. It is unmodified.
