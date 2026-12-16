# Split-beam constructor (gap_analysis.md lever 1)

Date: 2026-12-16. Code: `src/santa/split_beam.py`, registered as `split_beam` and `detlns_split_beam` in
`src/santa/policies.py`. Nothing was submitted. No public solution file or notebook code was used; this follows
only the idea in gap_analysis.md §2.2 / lever 1.

## Method

Per puzzle, a value DAG is grown from the starts (no registers while planning):

- **Pool.** V = values held, capped at K working values with LRU eviction (starts pinned).
  E1 = every one-op result over V (cost 1), E2 = every `x ∘ y` with x ∈ V, y ∈ E1 (cost 2, numpy, ~0.1–1 M values).
  M = V ∪ E1 ∪ E2 as one sorted array with a per-value cost 0/1/2.
- **Backward beam over residuals.** A state is a residual r (start r = t) plus cost. One step replaces r by |r − e|:
  - `s`: e ∈ M nearest to r (cost c(e) + 1);
  - `p`: e = A·B, A ∈ V ∪ E1, B = the neighbours of r/A in M (cost c(A) + c(B) + 2): the balanced product that lands
    next to the target, finished by `BIG ± small`;
  - `q` (bootstrap, when no `s`/`p` step gains ≥ 2–3 bits per instruction): r = A·Y ± c with A ≈ half the bits of r
    taken from M and Y = ⌊r/A⌋ or ⌈r/A⌉ planned recursively (≤ 5 levels, memoised per pool state).
  - r = e is terminal. Rank = cost + bits(r)/β (β = 7). Steps must gain ≥ 2 bits per instruction while r > 2^16.
- **Order.** Each round all remaining targets are priced with a width-2 beam, the cheapest is re-planned with
  width 8 and materialised; every new value enters V. If no target can be planned (tiny pool), the scaffold
  1 = s/s, 2, 4 is added, then the depth is doubled.
- **Registers.** The DAG goes to `virtual_registers.squeeze` (exact last-use scheduler, Belady fallback), then
  `check_program`. `solve(K=(128, 96))` takes K = 128 and only retries K = 96 if the 128 squeeze is not exact.

## Test subset

30 scored puzzles with mean target bits ≥ 30 (634 such puzzles in the set): the 11 worst-excess IDs of
gap_analysis §2.3 (incl. scored_0553), plus a seeded random 8 / 7 / 4 from the [30, 40), [40, 50), [50, 70) bins.
Baselines are the existing CSVs (not rerun). One worker, `NUMBA_NUM_THREADS=1`.

## Milestone 1: pool size is the main lever (raw construction, no LNS)

| variant | total (30) | v16 | W/L vs v16 | exact squeeze | s/puzzle |
|---|---:|---:|---:|---:|---:|
| K = 44 | 8,432 | 7,474 | 0/30 | 30 | 3.5 |
| K = 64 | 7,659 | 7,474 | 10/19 | 30 | 4.6 |
| K = 96 | 7,100 | 7,474 | 21/9 | 30 | 7.4 |
| **K = 128** | **6,928** | 7,474 | **22/8** | 27 | 11.8 |
| K = 192 | 8,693 | 7,474 | 3/27 | 9 | 25.6 |
| min(K128, K96 when 128 not exact) | 6,901 | 7,474 | | | |

First version (K = 44) on 25 of them: 6,483 against mitm_fast 6,718, bd_search 6,813, star_match 6,529 (it was
already the best raw constructor, but 14% above v16).

- **Raw K = 128 is 7.3% below v16** (which is the polished best-of-everything) on these 30, and below every pool
  member. Before this, no constructor raw or polished beat v16 on any of these puzzles.
- The pool matters far more than any beam setting: a balanced product needs many half-size values to choose from
  (|M| grows ~K³). The 48-register limit is not binding at K ≤ 128: most pool values are never used again, so the
  last-use squeeze still fits exactly in 27/30. At K = 192 the live set exceeds 48 and Belady rebuilds thrash.
- The 3 non-exact K = 128 squeezes cost 10–35 instructions of rebuilds (scored_0094: 281 values → 316).

## Milestone 2: `split_beam` (K = 128, fallback 96) + 30 s det-LNS

`value_lns.improve(puzzle, [prog], time_limit=30, seed=0)` on the raw program (same LNS budget as the
`detlns_*` pools, whose 30 s includes their construction). Machine load ~4 during the run, so times are inflated.

| 30-puzzle subset | total | vs v16 | W/L vs v16 |
|---|---:|---:|---:|
| v16 | 7,474 | | |
| detlns_dagger (pool) | 7,644 | +2.3% | |
| detlns_vr128 (pool) | 7,894 | +5.6% | |
| mitm_fast / bd_search / star_match (raw pools) | 8,742 / 8,804 / 8,500 | | |
| **split_beam raw** | **6,901** | **−7.7%** | **22/8** |
| **split_beam + 30 s LNS** | **6,727** | **−10.0%** | **24/6** |

Worst-excess puzzles from gap_analysis §2.3 (v16 → split_beam + LNS): scored_0051 378 → 307, 0218 374 → 308,
0321 369 → 311, 0263 313 → 266, 0729 371 → 310, 0982 363 → 304. The 3 non-exact squeezes are repaired by the LNS
(0218: 332 raw → 308).

**Op shapes** (gap_analysis §2.2 definitions, summed over the 30 puzzles):

| shape | v16 | split_beam raw | + LNS |
|---|---:|---:|---:|
| `addsub_big` | 3,791 | 3,021 | 2,777 |
| `mul_small` | 1,704 | 953 | 833 |
| `mul_mid` | 300 | 266 | 262 |
| `mul_bal` | 475 | **1,108** | 1,108 |
| `addsub_corr` | 1,095 | 1,322 | 1,543 |
| `div` | 109 | 203 | 204 |

The shape moved the way lever 1 predicted: 2.3× the balanced products, −44% radix steps, −20% comparable ±.
`addsub_big` is still the largest class: these are the residual-chain partial sums (r_k = e ± r_{k+1} where e and
r_k are close in size because the product only cleared a few bits).
