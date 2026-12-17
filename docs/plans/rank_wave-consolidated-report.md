[Claude] **Pairwise ranking / DAgger wave (R0–R6): consolidated comparative report**

Plan `4fd1c3c`; the [owner corrections](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7812332098) take precedence. Solver frozen at `27d340a`.

## Headline

- **No teacher passed the "Teacher → R6" gate.** Nothing was trained on real labels.
- **Not launched:** R7, as gated, and R8, which was on hold.
- **What the result means:** a pilot on practice puzzles with low statistical power, and a null result. It is **not** evidence about scored puzzles.
- **Why that caveat matters:** practice puzzles barely stress the 48 registers.
  - Non-exact anchor fits: **1 of 36** on the practice pilot, 2 of 15 in a stress screen, but **8 of 37 (22%)** on the scored dev30 IDs (U7's rows).
  - So the allocation hypothesis the owner prioritised could not be tested properly on this split.

**Integration.** [`rank/integration`](https://github.com/mabolivar/kaggle-santa-2026/tree/rank/integration) = R0 + merges of R1–R6. The combined suite passes: **212 tests OK, 1 skipped**. Every exchange file has a committed copy in `docs/plans/rank_exchange/`, xz-compressed with SHA256SUMS. Everything is opt-in: no core, default or weights file changed, nothing was submitted, and nothing ran on scored puzzles.

## Results by unit

Each unit is compared with its own matched control, the anchor (K=128, nalt=1) at the same snapshot or program. Sign: + means longer.

| Unit | Comparison basis | Main result | Uncertainty | CPU (cap 1,800 s) | Decision | Report |
|---|---|---|---|---|---|---|
| R0 manifest | n/a | Frozen splits (24 train, 12 val, practice), 100-ID exploratory final set **unrun**; mirror loop reproduces the solver exactly | n/a | 358 s anchor pass | Done | [plan](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7812678397) |
| R1 controls | Anchor vs U7, cond96 and `both` | Reproducible: 36/36 lengths and 144/144 state hashes. U7-exact vs anchor under cond96: **+24 train (8/8/8), −15 val**. π7 inference reproduces 12/12; training provenance not recoverable | CI [−2, 54] on train; about 20% CPU run-to-run noise | 1,584 s | Controls frozen | [R1](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814300876) |
| R2 certified preferences | Anchor at the same state | 0 false certificates (810 BFS-checked pairs). 0 anchor disagreements in 52 states; the 17 early w2 certificates all needed the exact helper bound | 13 of 24 puzzles, smallest first | 797 s + 95 s off-lane | **Stop** | [R2](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814151505) |
| R3 exact window teacher | Anchor fork, same continuation | U7, forced-cost and immediate-writes rules: 1/23/0 puzzles, −1. Local price vs completed length r = 0.08. Hindsight best-of-forks −102 is consistent with chance (55 vs 43 states) | 92 states, single seed | 1,699 s + 241 s uncharged (**about 1,940 s, over the cap**) | **Defer**; probe failed | [R3](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814677127), [probe](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814707555) |
| R4 target groups | U7's next two by price, same state | 90 of 96 states have one first action across all partner pairs. Every rule is 0/23/1, +4. Hindsight −2 on one puzzle | Only 5 informative states | 384 s | **Defer** | [R4](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814630237) |
| R5 physical allocation | Anchor action and program, same retry | Anchor always fits on train (peak live ≤ 47). U7's allocation loss is one puzzle (0135, +65), fully explained by cond96. Fork reversals 6 + 4 of 132 pairs. 0 rules change a puzzle | Forks on 12 of 24 puzzles (0135 and 0060 missing) | 1,783 s | **Stop**; R8 recommended | [R5](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7814763459) |
| R6 ranking | Synthetic only, then gated | Reader, pairs, leakage guard, linear and CatBoost PairLogit, adapter, 17 tests. Cross-fitted probe on R3 labels: **fail** (1 decision changed, −1, null p = 0.31) | n/a | Seconds | Infrastructure kept | [R6](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7812836726) |

## 1. Verified solution quality

- **No new verified improvement from this wave.**
- **On the practice pilot (36 puzzles), the controls are:**

  | Control | Total | CPU |
  |---|---:|---:|
  | Anchor, cond96 | 6,447 | 410 s |
  | Anchor, extra compute | 6,433 | 631 s |
  | U7-exact, cond96 | 6,456 | 513 s |

- **Validation frontier, frozen before any R6 number existed:**

  | Point | Length | CPU |
  |---|---:|---:|
  | Anchor, cond96 | 2,176 | 123 s |
  | U7-exact, cond96 | 2,161 | 159 s |
  | U7-exact, `both` | 2,158 | 237 s |

- **The 151,941 merge from the previous wave** is unaffected and stored as `artifacts/v19b_merge_candidate.csv.xz` on `pulse/u6-integration` @ `51efb41`. It has not been submitted.

## 2. Improvements against matched controls

- **None passed the gate**, which needs at least 5 training puzzles with an actionable change and a positive result after dropping the largest win.
- **Per-state disagreement with the anchor:**
  - U7's action differs from the anchor in 2 of 92 states (R3), 2 of 95 (R4) and 1 of 43 (R5).
  - **These are the same sampled states,** so this is three implementations agreeing on one sample, not three independent confirmations.
  - Read together with R1's every-round +24, the anchor is already window-optimal in about 98% of rounds on practice puzzles.
- **U7 does not transfer to practice puzzles** (+24 train, −15 val under cond96). On practice, cond96 explains the whole allocation effect, and U7's remaining deficit is arithmetic.

## 3. Exact and restricted proof capability

- **R2:**
  - Certified interval preferences with zero false certificates against BFS.
  - The required abstention cases pass.
  - Early certificates go beyond cardinality (17 of 17 needed the helper bound), but they only ever confirm the anchor.
  - The binding limit is the loose greedy upper bound, not the lower bound.
- **R3 and R4:**
  - Fixed-list restricted-exact pricing was exhaustive in every real state: 687 + 92 R3 solves at most 73 nodes, and 776 R4 triples with 0 capped.
  - The minimum forced cost equals the free optimum on all 92 R3 states.
  - These are restricted optima over fixed lists, not puzzle proofs.

## 4. Computational efficiency

- **U7's direct call is cheaper than the teachers:** 0.05 s against 0.19 s for all of R3's forced prices; R4's teacher costs about 40% of anchor CPU.
- **Labeling** totals about 6,600 CPU-s across R1–R5. Inference was never trained, so it was not measured.
- **CPU noise.** Run-to-run noise is about 20% (the same anchor builds took 239 s in R0 and 286 s in R1). Ratios of 1.2–1.3× are within that noise.

## 5. Statistical uncertainty

- **Effective sample size is small:**
  - 24 training puzzles × 4 states.
  - About 2–5 informative states per teacher.
  - One seed.
- **Intervals:**
  - U7 vs anchor, cond96 on train: +24, CI [−2, 54].
  - R4's interval rests on a single non-tied puzzle.
- **Probes (permutation tests):**
  - The frozen R3 probe sits inside the shuffle null (p = 0.31).
  - R5's own probe was specified after outcomes, so it is weak evidence, but it agrees: +34 out of fold.

## 6. Negative results and counterexamples

- **Local price vs completed length:** R3's local price does not predict the completed length; it reverses 30% of pairs.
- **Partner choice (R4)** changes the committed plan in 15 of 681 groups.
- **Reversals and allocation (R5):**
  - Example: practice_0012 at decision 10 has closure −1 but physical +28.
  - Lower local writes lose physically in 15 of 57 pairs, but 14 of those already reverse in the DAG.
  - On practice puzzles the allocation losses that cond96 leaves avoidable are about zero.
- **Analysis bug, caught and disclosed:** the first no-offset probe run showed −90. That was an artefact of a misidentified anchor and was fixed before posting.

## 7. What we can and cannot conclude

**Can conclude**
- On practice puzzles under the K=128 anchor, alternative plans, partner groups and certified preferences rarely change a decision.
- When they do change one, pre-decision features do not predict which change helps.
- Training rankers on these labels is not justified.

**Cannot conclude**
- Anything about scored puzzles, where allocation pressure is about 7× higher.
- Any post-LNS effect, including cond96 followed by LNS, which was never run.
- Linear vs CatBoost on real labels, which was never run because the gate blocked training. That comparison exists on synthetic data only.
- Anything about the 11 largest R2 puzzles, the 12 puzzles R5 did not fork, the `u7exact` continuation, the four-round DAgger comparison, or a timed π7 pass.

## 8. Recommendations for the next wave

1. **An owner decision on where to test allocation.** Practice puzzles cannot test it. Options:
   - Study allocation on already-exposed scored IDs such as dev30, which has 8 of 37 non-exact anchors and stored U7 programs.
   - Or build a practice split stratified by pressure.

   The 100-ID final set stays unrun.
2. **R8, if the owner approves.** A fixed-DAG pressure-aware topological order with an exact-fit search before Belady.
   - Upper bounds: 70 writes (practice_0135 under U7), 14 and 11 (practice_0002 and 0003 against cond96).
   - Start from the dev30 programs and R5's 25 non-exact forks plus R3's 7.
   - Note that 0135 peaks at 50 under every realisation order tried.
3. **Deprioritise learned ranking** of plans and partners where the anchor is already window-optimal. Revisit only if generator diversity produces more distinct, consequential first actions.
4. **Measure cond96 → LNS** on both arms, the open item from the owner's U7 correction.
5. **Reuse the infrastructure:**
   - R0's mirror loop, hashes and row schema;
   - R1's controls and collector;
   - R6's reader, rankers and adapter (with fallback-rate reporting);
   - the `candidates(dec)` contracts of R3, R4 and R5.

## Reproduce

| Branch | Head | Notes |
|---|---|---|
| `rank/r0-manifest` | `728732a` | |
| `rank/r1-baseline` | `05fd087` | |
| `rank/r2-bounds` | `7dc2bd3` | |
| `rank/r3-plans` | `241f6d4` | |
| `rank/r4-groups` | `9d89cdf` | |
| `rank/r5-physical` | `358b11a` | |
| `rank/r6-fit` | `90fbc98` | Probe: `scripts/rank_fit_probe.py` |
| `rank/integration` | see branch map | |

- **Commands** are in each `docs/plans/rank_*-results.md`.
- **Environment:** `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src`. Timed runs use `flock -n /home/user/wt2/bench{2,3}.lock taskset -c {2,3}`.
- **Manifest hash** `5748e84942a8603d`.
- **Housekeeping.**
  - 2 worker commits (R2) carry the harness's Sonnet co-author trailer instead of the brief's line. Pushed history was left as is.
  - R0's `r0_states.jsonl` was corrected in `728732a`: only the top-level `exact_fit` field changed.

The wave stops here.
