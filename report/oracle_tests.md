# Oracle behavioural test set (2026-12-16)

**Status:** first version. Script: `scripts/oracle_tests.py` (`--n 25 --seed 0`, `--extra 60` for a rich pool).

**Did we have this before?** No. `distance_oracle.md` §2 calibrated h against costs found by our own Planner or an
exact ≤ 3 table, which measures agreement with our (weak) solver, not the behaviour we want. These tests use
cases with a known short **witness** program of length L built by construction, so the true cost is ≤ L.

**Desired behaviours (families, t < 2^60, V = 3 random starts in [2, 400)):**

| family | witness | L | behaviour tested |
|---|---|---:|---|
| prod | t = a·b ± c | 2 | sees products of held values |
| square | t = s^(2^k) ± c | k+1 | grows by repeated squaring |
| bal2 | t = (a·b ± c)(d·e ± f) ± g | 6 | balanced split into two half-size factors |
| bal3 | bal2-like Z, then Z·(h·i ± j) ± k | 10 | balanced split, two levels |
| horner | radix-x chain with small digits | 2(n−1) | sees a radix chain when that is the structure |
| shared | H = a·b ± c; t1 = H·d·e ± g, t2 = H·f·h ± i (priced in sequence, t1's plan materialised) | 8 | builds a helper that the next target reuses |

Oracles: **split** = `split_beam.plan_target` (width 8; the new oracle, pricing by its own plan length),
**bits** = bits(t)/7 (old cost-to-go, scaled), **h** = `DistanceOracle.h` (radix oracle).

## Results

**Sparse pool (only the 3 starts, like the first targets of a puzzle)**

| family | L | split ≤ L | split mean | no plan | h mean | h ≤ L |
|---|---:|---:|---:|---:|---:|---:|
| prod | 2 | 100% | 2.00 | 0 | 2.0 | 100% |
| square | 3 | **0%** | **12.20** | 0 | 4.1 | 44% |
| bal2 | 6 | **8%** | 11.75 | 1 | 11.2 | 8% |
| bal3 | 10 | **0%** | 26.81 | 4 | 19.3 | 0% |
| horner | 14 | 4% | 26.04 | 0 | 15.7 | 12% |
| shared | 8 | **92%** | 7.48 | 0 | 11.0 | 8% |

Pairwise rank agreement with L (pairs of similar target size): split 0.64, bits 0.74, h 0.70.

**Rich pool (+60 unrelated values up to 2^24, like a puzzle in progress)**

| family | L | split ≤ L | split mean | h mean | h ≤ L |
|---|---:|---:|---:|---:|---:|
| prod | 2 | 100% | 2.00 | 2.0 | 100% |
| square | 3 | **0%** | 6.72 | 4.0 | 48% |
| bal2 | 6 | 36% | 8.04 | 6.4 | 44% |
| bal3 | 10 | 60% | 10.08 | 8.9 | 76% |
| horner | 12 | 64% | 11.16 | 10.6 | 72% |
| shared | 8 | 32% | 11.28 | 10.2 | 12% |

Pairwise rank agreement with L: split 0.77, bits 0.74, **h 0.90**.

## Reading

- **Achieved:** products of held values (exact table) and, with a sparse pool, reuse of a helper by the next
  target (92%).
- **Not achieved: squaring.** s⁴ ± c (L = 3) is priced 6.7–12. E2 has V∘E1 but not E1∘E1, so s²·s² is not a
  cheap value, and a product A·A is charged c(A) twice. Deeper ladders (s⁸) are invisible.
- **Not achieved from a sparse pool: balanced recursion.** bal2 8%, bal3 0% (4 cases with no plan at all). This
  is the first-target situation, where the gap analysis found prefix excess. In real runs the builder recovers
  because the pool fills up with earlier targets' helpers.
- **Rich pool:** split is close to the witnesses on bal3/horner, but sharing falls to 32% (unrelated values
  distract the greedy choice), and h ranks cases best (0.90).
- These are synthetic cases; the witness is only an upper bound; 25 cases per family.

## Concrete fixes this suggests (each testable here in seconds before a 30-puzzle run)

1. Add E1∘E1 products/squares to the cheap set, and charge a repeated factor once (A·A, or B built from A).
2. Seed a squaring ladder of each start (s², s⁴, s⁸ …) as pool values.
3. Use h (radix oracle) instead of bits(r)/β for the leftover estimate, or min(h, bits/β).
4. Allow the recursive split earlier when the pool is sparse (first targets).
