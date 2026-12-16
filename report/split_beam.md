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

**Equal-time check.** v16 given the same 30 s of LNS (seed 0) goes from 7,474 to 7,458. split_beam + 30 s LNS
(6,727) is **−9.8%** against that, W/L 24/6. By mean target bits (n, v16 + 30 s LNS → split_beam raw → + LNS, wins):

| bin | n | v16 + LNS | split_beam raw | + LNS | wins |
|---|---:|---:|---:|---:|---:|
| [30, 40) | 8 | 1,273 | 1,327 | 1,288 (+1.2%) | 3/8 |
| [40, 50) | 8 | 1,579 | 1,557 | 1,499 (−5.1%) | 7/8 |
| [50, 70) | 14 | 4,606 | 4,017 | 3,940 (−14.5%) | 14/14 |

The gain grows with target size. Of the 6 losses, 5 are in the 30–40-bit bin and 1 is scored_0436 (40–50 bits,
153 against 122). Below about 40 bits the v16 lineage is still mostly better. A per-puzzle min keeps both.

**Unbiased projection.** 11 of the 30 puzzles are the hand-picked worst-excess IDs, 10 of them in [50, 70), so the
−10% above overstates the gain. The 19 random puzzles alone, as per-puzzle min(split_beam + 30 s LNS, v16) against
v16:

| bin | random n | v16 | split_beam raw | min(+LNS, v16) | change | puzzles in set | v16 there | projected |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [30, 40) | 8 | 1,276 | 1,327 | 1,254 | −1.7% | 287 | 47,109 | −0.8k |
| [40, 50) | 7 | 1,375 | 1,354 | 1,274 | −7.3% | 232 | 49,933 | −3.7k |
| [50, 70) | 4 | 1,068 | 979 | 969 | −9.3% | 115 | 35,308 | −3.3k |
| **≥ 30 bits** | 19 | | | | | 634 | 132,350 | **≈ −7.8k (−5.9%)** |

Reweighting by bin size projects about **−7.8k on the 160,885 total**. That is inside the 7–12k estimate of
gap_analysis lever 1, but it rests on 19 puzzles (4 in the top bin), so treat it as ±3k.

## Learned cost-to-go (`ctg="learned"`)

The bits version (`ctg="bits"`, rank = cost + bits(r)/7) stays the default and is unchanged. With
`ctg="learned"`, the beam ranks children by cost + h(r), where h is a ridge regression
(`split_beam.CostToGo`, weights in `src/santa/split_beam_ctg.json`). It is registered as `split_beam_learned` and
`detlns_split_beam_learned`.

- **Labels.** Each target's chosen plan is a residual chain t = r_0 → r_1 → … → terminal. For every r_i the label
  is the planned instructions from r_i to the terminal (Σ of step costs), and the features are computed against
  the pool at that moment.
- **Features** (16, scale-free, vectorised per beam layer):
  - bits(r), and bits(r)² / 64;
  - the log gap to the nearest value in M, in V ∪ E1 and in V, plus the cost of the nearest M value;
  - log |M|, log |A|, log |V|, log2(limit);
  - popcount fraction and trailing zeros;
  - bits of the best exact quotient r / v for v ∈ V (v < 2^24);
  - max(0, 16 − bits);
  - bits · log |M|.
- **Training data.** 50 practice puzzles with mean bits ≥ 30 (seeded shuffle of the 125 such), constructed with
  the bits version at K = 128. That gives 3,630 samples, with a by-puzzle 80/20 split for validation.
  - Validation MAE: learned **0.74** instructions; linear in bits 1.01; bits/7 1.03. The fitted slope on bits
    alone is 0.149 ≈ 1/6.7, so β = 7 was already calibrated.
  - In the fitted model the gap to the nearest M value and the pool sizes carry most of the weight.
- **Held-out evaluation.** The same 30 scored puzzles (no scored puzzle used in training), K = (128, 96), then
  30 s LNS:

| 30 scored puzzles | values planned (K = 128) | raw | + 30 s LNS | W/L vs v16 (raw / LNS) | exact squeeze | s/puzzle |
|---|---:|---:|---:|---:|---:|---:|
| bits (baseline) | 6,865 | 6,901 | **6,727** | 22/8 / 24/6 | 27/30 | 13.6 |
| learned (round 1) | **6,839** | **6,890** | 6,756 | 21/8 / 23/7 | 24/30 | 21.5 |
| learned vs bits, W/L | 16/9 | 14/12 | 15/9 | | | |
| learned round 2 (DAgger: +50 practice puzzles constructed with round 1, refit on 7,343 samples) | 6,851 | 6,917 | 6,773 | 22/7 / 23/7 | 23/30 | 21.1 |
| per-puzzle min(bits, learned r1) + LNS | | | 6,680 | | | |
| per-puzzle min(bits, r1, r2) + LNS | | | 6,656 | | | |

**Reading.** The model predicts better (MAE −27%), but the search hardly changes:
- −0.4% values planned and −0.2% raw;
- +0.4% after LNS (the totals are within seed noise; W/L favours learned 15/9);
- 1.6× slower, because of the feature cost per layer;
- 3 more non-exact squeezes, which are where the learned plans lose their edge.

The ranking within a beam layer is decided mostly by cost, and bits(r) already explains most of h. Taking the
per-puzzle min of the two lineages gives −0.7% (6,680), which is what a second lineage of any kind is worth.

Round 2 (on-policy samples from the learned beam, val MAE 0.74 again) does not help either. Raw is +0.2% against
bits (W/L 15/15) and +LNS is +0.7% (12/17). The shipped `split_beam_ctg.json` is round 1. **Decision:** keep
`ctg="bits"` as the default. The learned variant stays selectable (`split_beam_learned`) and is only useful as an
extra lineage.

## Full run

`scripts/run_split_beam.py` is resumable, keeps per-shard logs, has a merge step and a per-puzzle alarm (300 s).
Timings were taken under machine load of about 4:

| run | per puzzle | 634 puzzles on 1 CPU | on 2 CPUs | on 4 CPUs |
|---|---:|---:|---:|---:|
| raw | about 14 s | about 2.5 h | about 1.2 h | about 40 min |
| `--lns 30` | about 44 s | about 7.7 h | about 3.9 h | about 2 h |

The coordinator started the `--lns 30` run in 4 shards (`--shard k/4 --out submissions/split_beam_s{k}.csv`).
Merge it with `python scripts/run_split_beam.py --merge 'submissions/split_beam_s*.csv.jsonl' --out
submissions/split_beam.csv`.

## Not done / next

- **The shared-helper step is not implemented.** The task asked for "create a new helper H that serves the most
  remaining targets". Here the `q` split recurses on a private Y, and sharing happens only through the pool.
  `addsub_big` is still the largest shape class (residual-chain partial sums).
  - Next: when no product clears enough bits, pick H ≈ r/X with X ∈ V by how many remaining targets t′ get a
    residual < 2^(bits(t′)/2) against H · M.
- **Wider exact fit.** K = 128 is the best pool size. The limit is the squeeze (3/30 non-exact). A pool eviction
  that is aware of liveness could allow larger K.
- **30–40-bit puzzles.** split_beam alone is mostly worse there. The per-puzzle min handles this.
