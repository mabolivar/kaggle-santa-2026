# Wave 6 R0 confirmation: results

Protocol frozen at `dfcc27b` (docs/plans/w6_r0_manifest.json) before any evaluation-parent outcome. Directive: comment 7827192872.
Evaluation parents: 0188, 0155, 0135, 0023, 0127 × seeds 0, 1, 2 (15 pairs, seeds outermost, arm order alternating by pair index).
The exploratory parents 0143/0180/0091 are **not** combined with this decision.

Arms: R0 = Wave 5 G3 `r0()` (8-plan root menu, each completed by the unchanged builder, best verified). Control = G3 `restart()` (deterministic construct, then seeded constructs), only candidates completed inside R0's charged construction CPU (strict prefix). Each arm then received 30 s of identical seeded `value_lns.improve` (seed = pair seed).

## Coverage and validity
- 15/15 pairs ran, 15/15 valid. No arm took the fallback, and no pair is missing.
- 60 saved programs (pre/post × 2 arms × 15) were independently replayed with `check_program`. Their lengths and full sha256 match rows.jsonl (0 mismatches).
- The control's deterministic restart (j=0) reproduced the frozen incumbent sha in all 15 pairs.
- The R0 ceiling never bound: every menu plan completed within 120 CPU-s, the slowest at 102.4 s on 0135.

### Per pair

| pair | seed | parent | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | save pre | save post | W/T/L post | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 0188 | R0 | 77.3 | 200 | 203 | 194 | 199 | +3 | +5 | W | yes |
| 1 | 0 | 0155 | control | 49.7 | 142 | 143 | 139 | 137 | +1 | -2 | L | yes |
| 2 | 0 | 0135 | R0 | 102.4 | 303 | 313 | 299 | 309 | +10 | +10 | W | yes |
| 3 | 0 | 0023 | control | 54.8 | 172 | 174 | 168 | 168 | +2 | +0 | T | yes |
| 4 | 0 | 0127 | R0 | 52.3 | 174 | 175 | 170 | 171 | +1 | +1 | W | yes |
| 5 | 1 | 0188 | control | 77.3 | 200 | 203 | 192 | 200 | +3 | +8 | W | yes |
| 6 | 1 | 0155 | R0 | 49.7 | 142 | 143 | 138 | 136 | +1 | -2 | L | yes |
| 7 | 1 | 0135 | control | 102.4 | 303 | 309 | 299 | 306 | +6 | +7 | W | yes |
| 8 | 1 | 0023 | R0 | 54.8 | 172 | 173 | 169 | 170 | +1 | +1 | W | yes |
| 9 | 1 | 0127 | control | 52.3 | 174 | 175 | 170 | 172 | +1 | +2 | W | yes |
| 10 | 2 | 0188 | R0 | 77.3 | 200 | 203 | 194 | 198 | +3 | +4 | W | yes |
| 11 | 2 | 0155 | control | 49.7 | 142 | 142 | 139 | 134 | +0 | -5 | L | yes |
| 12 | 2 | 0135 | R0 | 102.4 | 303 | 312 | 300 | 309 | +9 | +9 | W | yes |
| 13 | 2 | 0023 | control | 54.8 | 172 | 173 | 167 | 170 | +1 | +3 | W | yes |
| 14 | 2 | 0127 | R0 | 52.3 | 174 | 174 | 170 | 170 | +0 | +0 | T | yes |

### Per parent (seed means)

| parent | incumbent | n | R0 pre | ctl pre | R0 post | ctl post | save pre | save post | W/T/L pre | W/T/L post | pair W/T/L post |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0188 | 203 | 3 | 200.00 | 203.00 | 193.33 | 199.00 | +3.00 | +5.67 | W | W | 3/0/0 |
| 0155 | 143 | 3 | 142.00 | 142.67 | 138.67 | 135.67 | +0.67 | -3.00 | W | L | 0/0/3 |
| 0135 | 313 | 3 | 303.00 | 311.33 | 299.33 | 308.00 | +8.33 | +8.67 | W | W | 3/0/0 |
| 0023 | 174 | 3 | 172.00 | 173.33 | 168.00 | 169.33 | +1.33 | +1.33 | W | W | 2/1/0 |
| 0127 | 181 | 3 | 174.00 | 174.67 | 170.00 | 171.00 | +0.67 | +1.00 | W | W | 2/1/0 |

### Sums

| quantity | pre-LNS | post-LNS |
|---|---|---|
| parent-level summed saving (seed means) | +14.00 | +13.67 |
| ... excluding largest parent win (governing) | +5.67 (dropped 8.333333333333314) | +5.00 (dropped 8.666666666666686) |
| pair-level summed saving | +42 | +41 |
| ... excluding largest pair win | +32 (dropped 10) | +31 (dropped 10) |
| parents won by R0 (of 5) | 5 | 4 |
| pair W/T/L post-LNS | | 10/2/3 |

### Frozen decision rule

- all 15 pairs valid: **True** (15 valid rows, 0 missing)
- R0 wins >= 3 of 5 parents after LNS: **True** (4)
- parent-level post-LNS saving excluding largest win > 0: **True** (+5.00)

**Verdict: ADVANCE to a larger proposal**

## Verdict
The frozen rule says **ADVANCE to a larger proposal**:
- all 15 pairs are valid;
- R0 wins 4 of 5 parents post-LNS;
- the parent-level post-LNS saving excluding the largest win (0135, +8.67) is +5.00 > 0.

The frozen choice of parent-level "largest win" does not decide the outcome. Every reading stays positive post-LNS:
- parent-level: +5.00;
- dropping the single largest pair: +31;
- dropping all three 0135 pairs: 41 − 26 = +15.

No submission and no change to solver defaults were made.

## Magnitude relative to the objective (no projection)
- Post-LNS, R0 saves +13.67 instructions summed over seed means of 5 parents, or +5.00 without 0135.
- These parents' incumbents total 1,014 instructions, so the effect is about 1.3% of their length. Without 0135, it is +5.00 on 701 instructions, about 0.7%.
- The objective needs 15,195 of 151,941, a 10% reduction on average.
- At this size, R0 cannot plausibly deliver the objective alone. At most it could be a minor component of it.
- This is a statement of relative size only. It is not a portfolio estimate.
- The saving is measured against matched builder restarts plus the same LNS, on five dev parents. It is not measured against the pipeline that produced the 151,941 portfolio, so no gain over the portfolio is shown.

## Observations and caveats
- **0155:** R0 wins pre-LNS (+0.67) but loses all three post-LNS pairs (−3.00 mean). On this parent, construction gains did not survive local search. The control's start was the j=0 incumbent in pairs 1 and 6, but j=6 in pair 11, which is the largest loss at −5. No single cause is claimed.
- **Where the effect comes from:** it is concentrated in 0135 (+8.67) and 0188 (+5.67). 0023 and 0127 are +1.33 and +1.00 (pair W/T/L 2/1/0 each).
- **Pre-LNS lengths:** R0 is deterministic, so its pre-LNS length is identical across seeds; only LNS varies. Control prefixes also vary little: the best eligible restart was j=0 in 7 of 15 pairs (pairs 0, 1, 2, 3, 5, 6, 10).
- **Timing:** `value_lns.improve` limits by wall clock. Measured process CPU was within 0.23 s of 30 s, and within 0.75% of wall, in all 30 calls. There were no mismatch flags. Seeded, wall-limited LNS is not bit-reproducible, so the saved witnesses are the evidence.
- **Control-first pairs:** these ran restarts to the full 120 s timed log, then kept only the matched prefix. The unused restarts are charged; control CPU for these pairs was 875.7 s, against 622.9 s for R0-first pairs.
- **Profiling and tests:** these used only fit parents 0038 and 0046 (ledgered), before the freeze.

## CPU (process CPU, docs/plans/w6_r0/ledger.jsonl)
| item | CPU-s |
|---|---|
| pre-freeze tests + profile (0038, 0046) | 172.7 |
| eval process total (setup, warm-up, hash check, all phases) | 2,736.7 |
| ... R0 construction actually computed (once per parent, cached) | 336.5 |
| ... R0 construction charged to comparisons (15 × matched T) | 1,009.4 |
| ... control restarts (all runs incl. unused/overshoot) | 1,499.0 |
| ... value_lns (30 calls) | 898.1 |
| validation replay | ~0.5 |
| correction line (report runs, pre-fix import shortfall, inline-call allowance) | 6.6 |
| **ledger total** | **2,916.5 of 5,400** (launch limit 4,800 never approached) |

Charged vs actual: each comparison is matched against R0's full measured construction time (49.7–102.4 s per parent). The R0 construction CPU actually spent was 336.5 s, because the deterministic output was computed once per parent and cached.

## Disclosures
- **Ledger corrections.** The ledger first under-counted a few seconds: the first 0038 test ran before the ledger counted interpreter start and imports, report runs were not charged, and ad-hoc inline Python calls were not charged. One explicit correction line of 6.6 s was added.
- **No `/usr/bin/time`.** The binary is missing on this machine, and the failed call spent no CPU.
- **Data file.** `data/practice_puzzles.csv` is read whole and filtered to the needed IDs immediately, as in G3. No sealed file was opened.
- **Open rules frozen at `dfcc27b`.** Each was fixed before any evaluation outcome:
  - strict matched prefix in both arm orders, with G3's overshoot-inclusive rule and equal-count control dropped;
  - control seed stream: `1000*s+j`;
  - parent-level governing sum;
  - LNS following arm order;
  - R0 cached per parent, with each pair charged its full measured cost.
