# Backward distance-to-starts oracle (`bd_dist`)

**Status (2026-12-16):** calibration done; integrating h into the backward demand search (`src/santa/bd_dist.py`).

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

## Next step
Use h as the ranking and cost-to-go in a copy of `bd_mitm.backward` (`src/santa/bd_dist.py`), first tuned on
calibration puzzles only, then evaluated on the warm-up subset `practice[::4]`.
