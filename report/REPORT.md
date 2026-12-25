# Santa 2026 – Elf Calculator: Working Report

> Living document. One section per iteration; newest results at the top of §4.

## 1. Problem summary

- 1,000 scored puzzles (`data/puzzles.csv`), 200 practice puzzles with labels (`data/practice_puzzles.csv`).
- Each puzzle: 48 registers, 1–8 starting values in registers `0..k-1`, ~27 targets on average (up to 32), and a `value_limit` ≤ 10^18.
- A program is a list of `["op", i, j, d]` with `op ∈ {+, -, *, /}`. Results must be positive integers ≤ `value_limit`, and division must be exact.
- Every target must appear in some register at least once.
- **Score = total number of instructions over 1,000 puzzles (lower is better).** There's no partial credit: any invalid program rejects the whole submission.
- Practice families: `independent`, `shared`, `multiplicative`, `mixed`, `tiny`.

| Reference point | Score |
|---|---:|
| Trivial lower bound (1 instruction per new target) | 26,898 |
| Public leaderboard top (mid-Dec 2026) | ~124k |
| `sample_submission.csv` baseline | 1,490,379 |

## 2. Repository layout

```
data/                 competition CSVs (not committed, see README)
src/santa/io.py       puzzle loading, submission read/write
src/santa/verify.py   exact replay of the calculator rules (run before every submit)
src/santa/solver.py   machine (register file + LRU allocation) and policies
scripts/solve.py      solve → verify → write submission; per-family stats on practice
submissions/          generated CSVs (not committed)
report/REPORT.md      this file
```

## 3. Method

### 3.1 Verification
`verify.check_program` replays each program with the official rules, including the instruction count, cell size,
register range, defined sources, positivity, exact division and the value limit. It scores
`sample_submission.csv` at exactly 1,490,379, matching the expected value.

### 3.2 Policy v1 – greedy + recursive mixed-radix builder
- **State:** the set S of values currently held in registers.
- **Target order:** first emit any target that's reachable in one step (repeating until none is left), then build the smallest remaining target.
- **Construction of a target t** (cheapest found):
  - 0 steps: t is already in S.
  - 1 step: `a op b`.
  - 2 steps: `x op c`, where x is a one-step value.
  - Otherwise, a bounded beam search over `t = a·q + r`, `t = a·(q+1) − s`, `t = a ± d`, halving, and +1. Here `a ∈ S` acts as the radix, and the search recurses on q, r, s and d.
- **Registers:** LRU eviction. The leaves and intermediates of the expression being emitted stay pinned until their last use.

### 3.3 Safety net
- Each puzzle runs under a timeout, and any exception is caught. A puzzle with no valid program falls back to the sample program (`--keep-best`).
- The written CSV is reloaded from disk and fully re-scored before it is submitted.

### 3.4 Policies to add next
- [x] Policy portfolio: `santa.policies.POLICIES` maps a name to a solve function. `scripts/solve.py` runs every policy per puzzle (each under the timeout), keeps the shortest valid program, and reports which policy won each puzzle. For now, v1 is the only policy.
- [x] Cheapest-next ordering (`src/santa/cheapest_next.py`, policy `v2_cheapest_next`). Each round it prices every remaining target with a shared small-budget planner, builds the cheapest one (ties go to the smaller target), and re-plans that target with the full budget.
- [ ] Reusable radix table: build pinned powers B, B², B³ and small digits once, then build each target with Horner (aimed at independent and mixed).
- [ ] Dead-code cleanup: drop instructions whose results are never used and that don't cover a target.

## 4. Results log

| Iter | Date | Policy | Practice score (LB ratio) | Scored total | Kaggle LB | Notes |
|---|---|---|---:|---:|---:|---|
| 0 | 2026-12-15 | sample_submission | – | 1,490,379 | – | provided baseline |
| 1 | 2026-12-15 | v1 greedy + mixed-radix, budget 1000, beam 3 | 52,620 (9.95×) | **253,519** (9.43×) | **253,519** (ref 59926318) | 0 failures; 141 s on 4 cores |
| 2 | 2026-12-15 | portfolio {v1, v2 cheapest-next}, best per puzzle | 49,996 (9.45×) | **239,799** (8.92×) | **239,799** (ref 59927524) | v2 wins 147/200 practice puzzles |
| 3 | 2026-12-15 | portfolio {v1, v2, P6, P3, P5} ([pulse_strategies.md](pulse_strategies.md)) | 50-puzzle subset: P5 11,889, P3 12,178, P6 12,256 (v2 12,364) | **230,996** (8.59×) | **230,996** (ref 59930907) | scored-set wins: P5 493, v2 168, P6 154, P3 140, v1 45; 3,017 s on 3 workers |
| 4 | 2026-12-15 | v3 + P4 `p4_hub_share` run alone, shorter program kept | – | **230,777** (8.58×) | **230,777** (ref 59931207) | P4 alone: 238,306; shorter than v3 on 256 puzzles. 3 P4 timeouts (scored_0279/0647/0982 overran the 30 s hard limit despite the 4 s internal deadline; v3 kept) |
| 6 | 2026-12-15 | v4 + `bd_backward_demand` (backward demand-set search, [bidirectional_pulse_analysis.md](bidirectional_pulse_analysis.md) idea 1) | – | **210,608** (7.83×) | **210,608** (ref 59934222) | bd alone: 216,070 at 0.26 s/puzzle (better than the whole v4 portfolio); shorter than v4 on 523 puzzles |
| 7 | 2026-12-15 | v6 + run of P5 (8 s, table_K=3) and fixed P4, shorter program kept | P5 @ 8 s: 11,709 on the 50-puzzle subset | **210,375** (7.82×) | see the Kaggle log | P5 alone 234,218, P4 alone 243,408; 83 puzzles improved over v6 |
| 8 | 2026-12-15 | v7 + `learned_v2` (user's pair-oracle idea: learned 7-weight cost model replacing the Planner's ranking heuristic, [pair_oracle.md](pair_oracle.md)) | 11,256 (−9.0% vs v2, held-out) | **207,934** (7.73×) | **207,934** (ref 59935654) | learned_v2 alone 221,699 at 2.5 s/puzzle; shorter than v7 on 327 puzzles |
| 9 | 2026-12-15 | v8 + `bd_search` (backward demand with 13 tuned configs: theta 4–6, down-weighted new small demands, look-ahead over the k largest demands; `bd_mitm.py`) | 10,088 (−10.4% vs bd base) | **194,515** (7.23×) | **194,515** (ref 59937390) | bd_search alone 195,767 at 0.87 s/puzzle; v8 still shorter on 243 puzzles |
| 10 | 2026-12-15 | v9 + `mitm_fast` (numba MITM with F3 level sets and 2 pool rebuilds; `mitm_fast.py`) | 9,860 (time_limit 150) | **188,099** (6.99×) | **188,099** (ref 59938018) | mitm_fast alone 195,717 at 7.4 s/puzzle; complementary to bd_search (each ~195.7k alone) |
| 11 | 2026-12-15 | v10 post-optimised with path relinking + ruin-and-recreate descent (`path_relinking.py`, `scripts/improve.py`, pool = v10, mitm_fast, bd_search, v8, v7; 10 s/puzzle) | — | **179,884** (6.69×) | **179,884** (ref 59938814) | −4.4% over v10; almost all from the R&R descent (see [path_relinking.md](path_relinking.md)) |
| 12 | 2026-12-16 | v11 + second PR pass (179,507) + forward policies planned with 128 virtual registers and squeezed into 48 (`learned_v2_vr128`, `v2_vr128`; idea from public notebooks, [public_notebooks.md](public_notebooks.md)) | — | **177,150** (6.59×) | **177,150** (ref 59942839) | learned_v2_vr128 alone 182,171 (best single policy; plain learned_v2 was 221,699) |
| 13 | 2026-12-16 | v12 post-optimised by `scripts/improve.py --method both` (path relinking, then value-set LNS with plateau moves; pool = v12, vr128, star_match, mitm_fast, bd_search; 20 s/puzzle, 3 workers) | — | **166,620** (6.19×) | **166,620** (ref 59946837) | −5.9% over v12, 0 errors |
| 14 | 2026-12-16 | v13 + `detlns_learned_vr128` (learned_v2 with 128 virtual registers, then 30 s value-set LNS, all puzzles; alone 171,005) + `bd_beam_bits` (backward beam, alone 190,954) | — | **165,638** (6.16×) | **165,638** (ref 59952970) | detlns shorter than v13 on 309 puzzles |
| 15 | 2026-12-16 | v14 + `detlns_dagger_vr128` (DAgger-corrected learned_v2 policy π4, 128 virtual registers, 30 s value-set LNS; alone 164,583, shorter than v14 on 481 puzzles) | — | **161,998** (6.02×) | **161,998** (ref 59957691) | −2.2% over v14, 0 errors |
| 16 | 2026-12-16 | v15 post-optimised by `scripts/improve.py --method both` (30 s/puzzle, 4 workers; pool = v15, detlns_dagger, detlns_vr128, vr128, star_match, mitm_fast, bd_search, bd_beam_bits) | — | **160,885** (5.98×) | **160,885** (ref 59961648) | −0.69% over v15, 0 errors |
| 17 | 2026-12-16 | v16 + `split_beam` (balanced-split constructor, K = 128, + 30 s LNS) on half of the ≥ 30-bit puzzles (shards 0–1 of 4: 318 puzzles, shorter on 214) + hub-fix leftovers | — | **156,882** (5.83×) | **156,882** (ref 59977130) | −2.5% over v16, 0 errors |
| 18 | 2026-12-16 | v17 + `detlns_dagger2_vr128` (DAgger π7, alone 160,961; shorter on 240) + `split_beam` on all 634 ≥ 30-bit puzzles (+30 s LNS) + 30 s PR/LNS on the 366 smaller puzzles | — | **152,146** (5.66×) | **152,146** (ref 59980405) | −3.0% over v17, 0 errors |

## 5. Observations / error analysis

v1 on the practice set (score / lower bound, budget 1000):

| Family | Score | Lower bound | Ratio |
|---|---:|---:|---:|
| independent | 19,416 | 1,307 | 14.86 |
| mixed | 15,724 | 1,356 | 11.60 |
| shared | 11,777 | 1,428 | 8.25 |
| multiplicative | 5,652 | 1,161 | 4.87 |
| tiny | 51 | 36 | 1.42 |

- Raising the search budget helps little (100 → 1000 gives -2.3%). The gains have to come from new policies, not from more search.
- `independent` and `mixed` are the worst. Targets there are unrelated large numbers, so each one is built nearly from scratch.
- The code review found these problems in v1 (fixed in c8c6835):
  - no per-puzzle error handling, so a single crash aborted the whole run;
  - an unbounded `a + d` recursion;
  - exponential re-walking of shared sub-expressions when emitting;
  - intermediates that were never unpinned, which could exhaust the 48 registers;
  - a `1 + 1` step emitted without checking it against `value_limit`.
- About 40% of targets in the shared, multiplicative and mixed families are exact multiples of another target or starting value (advisor's analysis).

### Portfolio v1 + v2 on the practice set

| Family | v1 ratio | v1 + v2 ratio |
|---|---:|---:|
| independent | 14.86 | 14.26 |
| mixed | 11.60 | 11.01 |
| shared | 8.25 | 7.70 |
| multiplicative | 4.87 | 4.63 |
| tiny | 1.42 | 1.42 |

### Literature: the Pulse algorithm
See [`pulse_algorithm_review.md`](pulse_algorithm_review.md). It covers the papers by Medaglia and co-authors, the core pruning ideas, and how they map onto this problem. The most transferable ideas are:
- incumbent-pruned depth-first search for each target, with the greedy plan as the initial upper bound and "path completion" to keep that bound tight;
- a depth-limited lookahead over which target to build next.

### Iteration 3: pulse-inspired policies
Designs: [`pulse_strategies.md`](pulse_strategies.md). Single-policy results on the 50-puzzle practice subset (every 4th puzzle; v2 = 12,364):

| Policy | Paper idea | Own score | vs v2 |
|---|---|---:|---:|
| P5 `p5_pulse_order` | ESPPRC path over targets, plus WCR14 queueing, best promise and greedy path completion | 11,889 | −3.8% |
| P3 `p3_backward_budget` | ESP16 bounding phase run backwards (user's idea): exact cost tables up to 4 instructions | 12,178 (raw 12,257) | −1.5% |
| P6 `p6_pulse_target` | CSP13 per-target DFS with incumbent bound pruning | 12,256 | −0.9% |
| P4 `p4_hub_share` | shared backward sets → non-target "hub" values | 12,253 raw | ≈ P3 raw |
| P7 `polish` | dead-code removal + redirect peephole | 0 removed | – |

- Searching over the *order* in which targets are built (P5) pays most. Deeper search for a single target pays little.
- P7 found no dead code: the solvers never emit a value that's already held, and plans contain only needed nodes.
- All gains come from shared, multiplicative and mixed puzzles. Independent puzzles barely move, so they need a different construction (e.g. a shared radix or digit table).
- The time-limited policies (P3, P4, P5) depend on wall-clock time. Their results vary by about ±0.3% with CPU load.

### Iteration 4: exactness analysis and the backward search
- [`exactness_analysis.md`](exactness_analysis.md): a component-by-component audit. Full exactness is out of reach except on the tiny family, which is already optimal. The arc set, not the search, is the bottleneck. The old P5 dominance label was unsound and is now fixed: sound, score-neutral, and it explores twice as many states.
- [`bidirectional_pulse_analysis.md`](bidirectional_pulse_analysis.md), from Cabrera et al. 2020: the paper's backward direction carries over as a search over *demand sets*. It repeatedly replaces the largest needed value v with `u·q ± r`, where u is another needed value, so that large targets are built from each other. The number of live demands is capped (the register resource). The small residual demands are built forwards.
- Result: the largest single gain so far (−8.7%), from changing how targets are built rather than searching harder.

### Iteration 5: learned oracle and meet-in-the-middle oracle
- `learned_v2` (user's pair-oracle idea): raw operand pairs don't transfer between puzzles, so the map is abstracted into a learned cost model with 7 weights (relative size, closeness to a held value, divisibility). It's fitted on practice puzzles, so the scored set isn't used. It gives −9.0% vs v2 on held-out practice puzzles, and is the first gain on the independent and mixed families.
- `mitm_f3` (exactness experiment 1): sorted level sets F0–F3 for a frozen pool of 40 values, splits `x op y` searched cheapest first, with residual recursion. On the 50-puzzle subset it scores 10,002, −19.1% vs v2 and −14.6% vs P5 at 8 s, at about 37 s/puzzle and 1.1 GB. Without F3 (`mitm_8s`) it scores 11,367 at 3.9 s/puzzle. The bottleneck is numpy speed when building F3.

## 6. Next steps
1. ~~Get the v1 public score~~ Done: 253,519 on Kaggle, matching the local verifier exactly.
2. ~~Policy portfolio + cheapest-next~~ Done (iteration 2).
3. ~~Pulse-inspired policies P3–P7~~ Done (iteration 3); P5 is the strongest.
4. Fix P4's internal deadline (3 puzzles overran 30 s). Give P5 a larger time limit, and use P3's exact tables for P5's child pricing.
5. A new construction for independent and mixed targets (shared radix or digit tables). These families are 14× and 11× the lower bound and dominate the remaining gap.

## Evaluation protocol

From 2026-12-17, new approaches are evaluated on **dev80** (`subsets/dev80.csv`, 85 stratified puzzles with
weights; `scripts/eval_dev.py`), which estimates full-set totals within 0.5%. See `report/dev_subset.md` for
the protocol and the results log. Full 1000-puzzle runs are reserved for methods that win on dev80 and for
submissions.

**Pending (not submitted): v19 candidate = 151,994** — v18 + the verified dev80 programs of the split_beam
portfolio and of split_beam `ctg="h"` (each + 30 s LNS); 16 puzzles changed. On hold (2026-12-17); full runs
not done (dev80 estimates −0.49% and −0.52%). File: `artifacts/v19_candidate.csv.xz`.
