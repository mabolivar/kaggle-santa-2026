# Backward distance-to-starts oracle (`bd_dist`)

**Status (2026-12-16):** warm-up subset done (h does not beat the bits control out of sample); scored subset `puzzles[::5]` running.

## 1. The oracle (`src/santa/distance_oracle.py`)

`DistanceOracle(starts, limit)` builds, once per puzzle, the exact 0/1/2-instruction table from the starting
values (`Planner.P` and the exact F2 set of `p3_backward_budget._forward2`), a set of small radices (starts at cost 0,
their one-step values below 2^16 at cost 1, and 2), and a bottom-up table H0 of the cost of every small digit.
Then

```
h(v | A) = min over radix a in A (cost 0) or the small radices (cost 1-2) of  build(a) + R_a(v)
R_a(y)   = 0 if y in A;  exact table cost if y is 1-2 steps from the starts;  otherwise
           min( mul(q) + [r>0](1 + c(r)),          y = a*q + r
                mul(q+1) + 1 + c(a-r) )            y = a*(q+1) - s   (signed digit)
mul(q)   = 0 if q == 1 else R_a(q) + 1
```

computed as a carry DP over floor(v/a^i) and floor(v/a^i)+1 (numba, int64). Digits are priced by the exact table,
else by H0 / a nested shallow h0 over the small radices (untabled small digit = 3). Exact division by an available
divisor is the zero-digit case. Radix 2 with digits 1 is the binary method. Cost: about 70 µs per value with
40 available values, plus about 0.2 s numba warm-up per process (cached on disk).

**h is a heuristic, not a lower bound.** Squaring (x·x), reuse of shared intermediates and combinations of two
large values can all make the true distance shorter than any radix expansion (example: from {1}, h(2^40+1) = 41,
but squaring reaches it in 7). It is not an upper bound either, because digits are priced from the starts only
and the untabled-digit price 3 is a guess.

## 2. Calibration (20 practice puzzles, `practice[2::4]`, 4 per family; disjoint from the warm-up subset and the `SEARCH_CONFIGS` tuning set)

"True" cost = exact BudgetTable cost when it is <= 3, else the Planner cost (budget 1000, beam 3), which is only an
**upper bound**. So a negative bias of h partly means the Planner is weak, not that h is optimistic.
Rank metrics are per-puzzle and then averaged. φ uses θ = 6. φ, bits and 0.18·log2 are all monotone in the bit length,
so they rank alike (small differences come from ties); the MAE after an affine fit puts all estimators on the
instruction scale.

### A: targets, from the starts (n=495, mean true cost 33.8)
| estimator | pooled Pearson | per-puzzle Spearman | per-puzzle Kendall | MAE raw | bias | MAE after affine fit | share est > true |
|---|---:|---:|---:|---:|---:|---:|---:|
| h | 0.812 | 0.668 | 0.571 | 12.75 | -12.33 | 10.42 | 0.11 |
| phi | 0.853 | 0.678 | 0.562 | 10.73 | +1.12 | 9.82 | 0.71 |
| 0.18log2 | 0.849 | 0.625 | 0.509 | 26.53 | -26.53 | 9.89 | 0.00 |
| bits | 0.850 | 0.663 | 0.556 | 13.80 | +7.06 | 9.87 | 0.79 |

### B: targets, starts + all smaller targets available (n=251, mean true cost 20.1)
| estimator | pooled Pearson | per-puzzle Spearman | per-puzzle Kendall | MAE raw | bias | MAE after affine fit | share est > true |
|---|---:|---:|---:|---:|---:|---:|---:|
| h | 0.868 | 0.438 | 0.376 | 5.56 | -4.65 | 4.76 | 0.22 |
| phi | 0.879 | 0.395 | 0.318 | 14.79 | +14.61 | 4.58 | 0.96 |
| 0.18log2 | 0.875 | 0.386 | 0.304 | 13.02 | -12.91 | 4.64 | 0.03 |
| bits | 0.876 | 0.395 | 0.318 | 20.54 | +20.54 | 4.63 | 0.99 |

### C: fresh q/r values priced by backward search, from the starts (n=1920, mean true cost 15.9)
| estimator | pooled Pearson | per-puzzle Spearman | per-puzzle Kendall | MAE raw | bias | MAE after affine fit | share est > true |
|---|---:|---:|---:|---:|---:|---:|---:|
| h | 0.865 | 0.946 | 0.846 | 5.64 | -5.45 | 4.69 | 0.07 |
| phi | 0.867 | 0.930 | 0.811 | 4.97 | -1.57 | 5.03 | 0.38 |
| 0.18log2 | 0.866 | 0.930 | 0.797 | 12.37 | -12.37 | 5.06 | 0.00 |
| bits | 0.866 | 0.930 | 0.811 | 6.97 | +4.41 | 5.05 | 0.80 |

**Reading.** h agrees with the truth a little better than bit length on *rank within a puzzle*:
Kendall 0.85 vs 0.81 on the fresh q/r values that the backward search actually prices (C), and Spearman 0.44 vs 0.40 for
targets mid-solve (B). On the *scale across puzzles* (pooled Pearson, MAE after an affine fit) it is no better than bits.
Raw h underestimates the Planner by 5 to 12 instructions, which is expected: the Planner is an upper bound, and h
never pays for register pressure or for digits that collide. Only 7–22% of values have h above the truth.
The signal is modest: h adds rank information that bit length lacks, but not much.

## 3. Integration (`src/santa/bd_dist.py`) and tuning on the calibration puzzles

All tuning used only the 16 non-tiny calibration puzzles (`practice[2::4]`, 4 per family). `bd_dist.backward` is a
copy of `bd_mitm.backward`; with `score="phi"` it reproduces `bd_mitm` exactly (checked on 6 puzzles).

### 3.1 h as the greedy ranking (one backward config, completed by `bd_mitm.complete`; total over 16 puzzles)

| config (θ, cap, xw, look) | φ (original) | `tie` (φ, h breaks ties) | `hclip` max(0, h−τ) | `ratio` (h(v) − Σh(fresh))/cost | `add` |
|---|---:|---:|---:|---:|---:|
| (6, 40, .5, 2) | 4,171 | 4,259 | worse on all 3 finished puzzles (+20–40%) | worse (+25%, one outlier ×5) | worse on 6/6 in a smoke test |
| (4, 40, .25, 5) | 4,140 | 4,070 | | | |
| (8, 38, 1, 1) | 4,597 | 4,418 | | | |

Replacing φ by h in the greedy score is clearly worse (`hclip`, `ratio`, `add`), and also 50–100× slower. The reason:
h is nearly *consistent* along its own radix path, so "h progress per instruction" is ≈ 1 for every sensible
reduction and the score stops discriminating; bit progress, which rewards dividing by a big existing demand, is
the better greedy signal. Using h only to break φ ties (`tie`) is a wash: −1.2% in total, ±5% per config/puzzle.

### 3.2 h as the cost-to-go of a backward beam (A*-style f = g + w·H(D))

Beam over demand sets: children = the 3 best φ-scored reductions of the largest demand; f = g + w·H(D), g = backward
instructions so far, H(D) = Σ_d h(d | starts + smaller demands) (radices that are demands are paid once). States
deduplicated by D; the 3 best terminals are completed. Control `bits`: the same beam with H replaced by
Σ (κ·bits(d) + c0), the per-puzzle straight-line fit of h against bit length (same scale, no oracle).
Greedy reference with the same base config (4, 40, .25, 5): 4,140.

| beam (θ, cap, xw, width, branch) | ctg | w | total | vs greedy | time (16 puzzles) |
|---|---|---:|---:|---:|---:|
| (4, 40, .25, 5, 3) | bits | 0.5 | 4,007 | −3.2% | 2 s |
| (4, 40, .25, 5, 3) | h | 0.35 | 3,984 | −3.8% | 41 s |
| (4, 40, .25, 5, 3) | h | **0.5** | **3,958** | −4.4% | 37 s |
| (4, 40, .25, 5, 3) | h | 0.7 | 4,042 | −2.4% | 35 s |
| (4, 40, .25, 5, 3) | h | 1.0 | 4,040 | −2.4% | |
| (4, 40, .25, 5, 3) | h | 2.0 | 4,103 | −0.9% | |
| (4, 40, .25, **10**, 3) | h | 0.5 | **3,928** | −5.1% | 69 s |
| (4, 40, .25, 5, **5**) | h | 0.5 | 3,997 | −3.5% | 59 s |
| (4, 40, .25, 5, 3), `tie` expansion | h | 0.5 | 3,983 | −3.8% | 37 s |
| (6, 40, .5, 5, 3) | h | 0.5 | 4,124 | −0.4% | 36 s |
| (4, 44, .5, 5, 3) | h | 0.5 | best on shared (217/224/200 vs ≈250/240/220) but the replay overflows the 48 registers on 6/16 | | 38 s |

The beam itself is most of the gain (−3.2% with the bits control). h as cost-to-go adds a further ≈1.2%
(3,958 vs 4,007 at w = 0.5), at about 20× the time. The cap-44 beam now retries at cap 42, 40, 38 when the replay overflows.

### 3.3 Shared-replacement scoring (coordinator's extra task), greedy, same 16 puzzles

`score="share"`: φ score plus β·Σ_{fresh x} gain(x)/den with gain(x) = Σ over the 8 largest other demands of
max(0, h(d | A) − h(d | A ∪ {x})), evaluated for the top-8 candidates. `helpers=True` also offers radices x that are not
demands: a − b, a // b, a // b + 1 for the 8 largest pool values (priced h(x | pool), = 1 for a difference of two demands).

| config | φ | β=0 + helpers | β=1, no helpers | β=1 + helpers | β=3 + helpers |
|---|---:|---:|---:|---:|---:|
| (4, 40, .25, 5) | 4,140 | 4,135 | 4,070 | 4,077 | 4,277 |
| (6, 40, .5, 2) | 4,171 | 4,179 | 4,196 | 4,229 | 4,312 |

Neutral within noise (−1.7% / +1.4%). Non-demand helpers are rarely picked and do not help. Large β hurts.

## 4. Warm-up subset: 50 practice puzzles `practice[::4]`

References: v2 = 12,364, bd base = 11,255, bd c13 (`bd_search`) = 10,088 (all reproduced here). Settings were fixed
before this run (from section 3). Beams: θ 4, w = 0.5, branch 3; "w10" = cap 40, xw .25, width 10; "cap44" = cap 44, xw .5,
width 5 (falls back to cap 42/40/38 if the replay overflows). Share greedy: (4, 40, .25, 5), β = 1, helpers on.
Single process, 617 s in total (≈ 12 s/puzzle; h-beams 2–8 s each, bits-beams ≤ 0.3 s).

| family | c13 = bd_search | h-beam w10 | h-beam cap44 | bits-beam w10 | bits-beam cap44 | share greedy | **bd_dist** = min(c13, h-beams) | + share | control min(c13, bits-beams) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| independent | 2,399 | 2,383 | 2,415 | 2,356 | 2,333 | 2,424 | 2,359 | 2,358 | 2,324 |
| mixed | 3,475 | 3,530 | 3,501 | 3,468 | 3,390 | 3,477 | 3,422 | 3,415 | 3,368 |
| multiplicative | 1,659 | 1,648 | 1,642 | 1,672 | 1,642 | 1,718 | 1,624 | 1,623 | 1,628 |
| shared | 2,549 | 2,579 | 2,534 | 2,611 | 2,566 | 2,680 | 2,485 | 2,479 | 2,502 |
| tiny | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 |
| **total** | **10,088** | **10,146** | **10,098** | **10,113** | **9,937** | **10,305** | **9,896** | **9,881** | **9,828** |
| vs c13 | +0.0% | +0.6% | +0.1% | +0.2% | -1.5% | +2.2% | -1.9% | -2.1% | -2.6% |

Per puzzle, the better h-beam beats the better bits-beam on 22, loses on 26, ties on 2.

Helpers (computed non-target values) per target / share used exactly once: bd_search 6.06 / 59.6%,
share greedy 6.22 / 58.0%, h-beam w10 6.11 / 57.2%. The shared-replacement score does not move these numbers
(public programs: 3.6 / 42%).

**Reading.** On this held-out subset the gain from a beam is real (−1.9% to −2.6% added to bd_search), but it comes
from the beam, not from h: the cheap bits cost-to-go is as good or better (control 9,828 vs bd_dist 9,896) and 20×
faster. The 1.2% edge of h seen on the 16 calibration puzzles did not carry over. The shared-replacement score is
worse alone (+2.2%) and adds only 15 instructions to bd_dist.

## Next step
Scored subset `puzzles[::5]` (200 puzzles) with the same components, against `bd_search.csv` and `v12.csv`
(log: `/tmp/claude-0/s/919499637705/scratchpad/dist/eval_scored.log`).
