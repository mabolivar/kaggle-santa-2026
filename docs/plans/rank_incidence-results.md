# I rank_incidence: fresh width-128 allocation incidence (pilot2 §1)

Branch `pilot2/i-incidence`, base `pilot2/manifest` @ 1d770db. **Manifest hash `07e4e410adfb6e1c`**, split `fresh_incidence` (40 IDs, seeded,
non-reserved, non-dev30, non-dev80). Reserved, dev30 and dev80 IDs were never built (asserted in the runner). Incidence only: no LNS, no retry, no tuning.

**Outcome-blind freeze.** Protocol and runner (`scripts/rank_incidence.py`) were committed before any build. Already known then: dev30 anchor 8/37 non-exact,
practice 1/36 (priors only). The interleave/anchor-first fallback rule was never triggered (budget sufficed, no `mode_switch.json`).

## Method
Per puzzle in manifest order: anchor = `rank_manifest.run_loop(K=128, nalt=1)`, then U7 exact = `run_loop(K=128, nalt=8, mode="exact", window=3)`.
On each resulting DAG (reachable closure): current `squeeze`, and R8 `schedule_squeeze`. Both programs verified with `check_program`.
Builds ran on bench lanes (core 2/3) via `flock -n`, chunks under 15 min, after an untimed (but charged) numba warm-up.
CPU ledger total **580.1 of 1,200 CPU-s** (builds 573.2 + warm-up + allocation 0.08), including the warm-up.

## Results (n = 40 puzzles per constructor; Wilson 95%)
| constructor | allocator | non-exact | rate | Wilson 95% |
|---|---|---:|---:|---|
| anchor K=128 | current `squeeze` | 1 / 40 | 2.5% | [0.4%, 12.9%] |
| anchor K=128 | R8 `schedule_squeeze` | 0 / 40 | 0% | [0%, 8.8%] |
| U7 exact K=128 | current `squeeze` | 1 / 40 | 2.5% | [0.4%, 12.9%] |
| U7 exact K=128 | R8 `schedule_squeeze` | 0 / 40 | 0% | [0%, 8.8%] |

Pooled constructor-builds, current allocator: 2/80 = 2.5% [0.7%, 8.7%] (the two builds are not independent evidence: same puzzles).

The non-exact cases (one per constructor, on different puzzles):
| puzzle | arm | virtual | squeeze length | R8 length | rebuilds removed | min peak (existing orders) | R8 peak | R8 order |
|---|---|---:|---:|---:|---:|---:|---:|---|
| scored_0331 | anchor | 278 | 297 | 278 | 19 | 50 | 47 | list-pos |
| scored_0956 | U7 | 254 | 278 | 254 | 24 | 49 | 44 | list-pos |

R8 fits exactly in both (length = virtual length, no rebuilds). Zero-intervention held: on the other 78 builds R8 returned the identical program (length equal, exact).
- **Rebuild instructions removed (sum of squeeze length minus R8 length):** anchor 19, U7 24 (43 total, each from the single non-exact case; all other cases 0).
- Sum of virtual lengths: anchor 6,092, U7 6,072 (U7 -20). Sum physical, squeeze: 6,111 vs 6,096; R8: 6,092 vs 6,072.
- Peak (min over existing realise orders) was at least 48 on 6 anchor and 5 U7 builds, max 50 (anchor) and 49 (U7), against 50 registers; most puzzles are far from the limit.
- CPU: build 258.9 s (anchor) and 314.3 s (U7) in total; allocation is negligible (squeeze 0.04 s, R8 0.04 s per constructor in total, 0.014 s max for a single R8 schedule).
- Two near-trivial puzzles (e.g. scored_0931, 2 instructions) are counted as exact fits like the rest.

## Comparison with other samples (information only, different selection)
| sample | anchor non-exact | Wilson 95% |
|---|---|---|
| dev30 (exposed, 37 IDs) | 8 / 37 (21.6%) | [11.4%, 37.2%] |
| practice (36) | 1 / 36 (2.8%) | [0.5%, 14.2%] |
| **fresh (this)** | **1 / 40 (2.5%)** | [0.4%, 12.9%] |

dev30 U7 was 7/37 (18.9%, [9.5%, 34.2%]) against 1/40 here. The fresh rate matches practice and is well below dev30; the intervals only just touch (12.9% against 11.4%),
which is consistent with dev30 having been pressure-enriched by earlier selection. Do not extrapolate dev30 rates to the full set: on this fresh sample the expected incidence
is on the order of 2.5% (upper bound roughly 13%), and allocator savings from R8 are correspondingly small in aggregate (43 instructions over 80 builds, 0.5 per build, all in 2 builds).
Sample is small: with 1 event per arm, differences between constructors (1 vs 1) are not informative.

## Reproduce
`taskset -c 2 flock -n /home/user/wt3/bench2.lock python3 scripts/rank_incidence.py` (resumable; ~10 s per build). Data: `docs/plans/rank_incidence-data/rows.jsonl`
(sha256 `1f5e7b438447b8e1465bf8fe2e1df34be9654923bc4635498b58c9748b4328f5`; 80 rows, DAG/program hashes, peaks, per-build CPU) and `ledger.jsonl`.
