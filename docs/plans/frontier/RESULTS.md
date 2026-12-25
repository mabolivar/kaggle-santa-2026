# Frontier phase: results (2026-12-22)

Direction from the user (chat, 2026-12-22): start from public solutions, use a small subset, iterate fast.
Puzzles: `subsets/frontier.json` → `subset` (12 ids). The `holdout` has not been searched. No program data is committed.

**Baseline.** Verified merge of open-licensed public files: 124,142. Our own best file: 150,854. Our contribution to the merge: 0.

**Submission rule (user, 2026-12-22): "Only our work".** Submit only programs built from our own starts. The public merge, scored_0644
and everything cooled from public or union starts are excluded. Cooling our own programs with fleongg's public engine is included;
its use must be credited. Own-work file `own_v21.csv`: 150,379 (kept outside git).

## 1. Starting from the public programs: nothing gained
Start: the 15 Dec public file (1,647 writes on the subset), 60 CPU-s per puzzle unless noted.

| Method | Branch | Saved |
|---|---|---:|
| value_lns (existing) | feat/fwd-pulse | 0 |
| C++ value-set annealer | frontier/anneal | 0 |
| Joint destroy, exact repair (k <= 4 solved) | frontier/joint | 0 |
| CP-SAT recombination with our 7 lineages (agent report, no output file to re-check) | frontier/recomb | 0 |
| value_lns, 2 x 40 min, and annealer, 40 min, on scored_0276 only | - | 0 |

From the live merge (1,635): public triwalk, 180 s: 0. Public slow cooling, 150 s: 0.

## 2. Engine comparison from 20 Nov public programs (1,773), 60 s per puzzle
| Engine | Saved |
|---|---:|
| value_lns (46-60 CPU-s per puzzle; the machine was busy) | 19 |
| our triple-closure walk (frontier/triple; agent report) | 18 |
| public triwalk (goodpjw2008, Apache 2.0) | 42 |
| other teams, 20 to 22 Nov (compute unknown) | 50 |

Triwalk gained on 6 of 7 related-target puzzles and on 0 of 5 "independent" ones.

## 3. Slow cooling (public engine by fleongg, Apache 2.0) from our own programs
| Stage | Total | Ties with public best | Below public best |
|---|---:|---:|---:|
| start (our 150,854 file) | 2,049 | 0 | 0 |
| 150 s, 1 seed | 1,786 | 2 | 0 |
| 600 s, 1 seed | 1,738 | 5 | 0 |
| public best | 1,635 | | |

From public starts at 150 s, short puzzles end at about the same length as from ours. Long puzzles (156+) keep much of
their start's structure, so ours stay 10-37 behind after 600 s.

### Extra seeds, 600 s each, from our own programs
| Puzzle | Public writes per target | Results | Public best |
|---|---:|---|---:|
| scored_0216 | 3.63 | 109, 109, 109, 110, 124 | 109 |
| scored_0667 | 3.74 | 117, 117, 117, 117, 149 | 116 |
| scored_0909 | 3.96 | 111 x 7 | 111 |
| scored_0714 | 4.22 | 135, 135, 135, 135, 136 | 135 |
| scored_0276 | 4.64 | 69, 69, 70 | 65 |

No run beat a record. The 16-run batch gave 9 ties.

### Where records still fall (15 to 22 Dec, public files)
| Writes per target | Puzzles | Improved that week | Writes saved |
|---|---:|---:|---:|
| under 3.9 (tiny excluded) | 498 | 36 | 39 |
| 3.9 to 5 | 134 | 74 | 222 |
| 5 and over | 352 | 229 | 430 |

Only 3 of the 12 subset puzzles are in the 3.9 to 5 range, so `subsets/frontier_soft.json` adds 8 random ones from it.

### Slow cooling where records still fall (`subsets/frontier_soft.json`), 600 s
| Puzzle | Our start | Cooled from ours (2 seeds) | Cooled from public (1 seed) | Public helpers kept | Public best |
|---|---:|---|---:|---:|---:|
| scored_0154 | 184 | 162, 163 | 142 | 43% | 140 |
| scored_0158 | 160 | 144, 148 | 139 | 68% | 136 |
| scored_0294 | 174 | 150, 152 | 136 | 83% | 135 |
| scored_0415 | 171 | 151, 152 | 140 | 97% | 140 |
| scored_0644 | 153 | 134, 137 | 132 | 25% | 131 |
| scored_0666 | 161 | 138, 143 | not run | | 136 |
| scored_0782 | 165 | 146, 146 | not run | | 137 |
| scored_0843 | 153 | 136, 136 | not run | | 132 |

No run beat a record. Cooling from ours kept 5-23% of our helpers and shared 0-9% with the public programs, so it built new
structures, but longer ones. The start decides the result here.

Long puzzles from the public programs, 1,500 s: scored_0034 161 (record 156), scored_0273 169 (record 166).

Decision: no long slow-cooling run from our own starts.

### Slow cooling from the 22 Nov public programs, 600 s, 2 seeds
Same 8 puzzles. These starts share 0-6% of their helpers with the current public programs.

| Puzzle | Start | Cooled | Public best |
|---|---:|---|---:|
| scored_0154 | 163 | 155, 156 | 140 |
| scored_0158 | 151 | 143, 144 | 136 |
| scored_0294 | 156 | 146, 153 | 135 |
| scored_0415 | 155 | 148, 150 | 140 |
| **scored_0644** | 141 | **129**, 134 | 131 |
| scored_0666 | 147 | 141, 143 | 136 |
| scored_0782 | 149 | 143, 147 | 137 |
| scored_0843 | 145 | 133, 138 | 132 |

**First record: scored_0644, 131 to 129**, checked against the public files refreshed on 22 Dec (124,132). That is 1 win in 16 runs,
2 writes for 2.7 core-hours. One event is too few to give a rate. Engine: fleongg; start: the 22 Nov public file from goodpjw2008.

**Longer runs, 1,650 s, 1 seed, same starts:** 158, 140, 149, 147, **128**, 138, 146, 135 in table order. scored_0644 improves again, 131 to 128.
Total 1,141, against 1,138 for the best of two 600 s runs, so longer is not clearly better than more runs.
Two of the three seeds on scored_0644 beat the record, so it is a soft record, not a lucky seed. Next: one 600 s run on each of 22 new
puzzles (`screen22` in `subsets/frontier_soft.json`) to measure how common soft records are.

**Screen result (22 new puzzles, 600 s, 1 seed, 22 Nov starts):** 0 below the public best, 5 ties, 17 above. Start 2,972, cooled 2,882,
public 2,790. Over all 30 puzzles tried from these starts, 1 record fell (scored_0644). Decision: no long screen.

### Union starts (`scripts/fr_union.py`), 600 s, 2 seeds
Load the values of two different programs at once, A (current public) and B (our best cooled one), and let cooling choose.

| Puzzle | A | B | Cooled | Helpers from A / B | Best known |
|---|---:|---:|---|---|---:|
| scored_0154 | 140 | 155 | 141, 143 | 78% / 8% | 140 |
| scored_0158 | 136 | 140 | 137, 140 | 71% / 0% | 136 |
| scored_0294 | 135 | 146 | 135, 136 | 89% / 6% | 135 |
| scored_0415 | 140 | 147 | 141, 143 | 68% / 4% | 140 |
| scored_0644 | 131 | 128 | 128, 134 | 11% / 21% | 128 (ours) |
| scored_0666 | 136 | 138 | 138, 138 | 3% / 83% | 136 |
| scored_0782 | 137 | 143 | 141, 143 | 7% / 28% | 137 |
| scored_0843 | 132 | 133 | 132, 132 | 7% / 6% | 132 |

No new record. Best of two totals 1,093, against 1,138 from the 22 Nov starts and 1,084 for the best known. Half the puzzles mostly
kept program A, so part of this is just staying near a good start; there is no two-seed run from A alone on all 8 to separate the two.
scored_0843 ties the record with a largely new program. A second round was stopped unfinished: it uses public programs.

### Own-work pass (22 Dec)
Slow cooling on 710 of our own programs (20 to 200 writes), 14 s each, 1 seed, about 40 minutes on 4 cores: 86,322 to 79,105.
Own-work file `own_v22.csv`: **143,162**, from 150,379. SHA-256 starts b5ff63f3b95f058c.
Then the 250 programs over 200 writes, 35 s each: 61,663 to 60,444 (166 improved). Own-work file `own_v23.csv`: **141,943**, SHA-256 starts
4161631f8dcac550. On 233 of the 250 the engine also found value sets that its scheduler could not fit into 48 registers.

**Scheduling time test:** 16 random programs over 200 writes, 90 s cooling, same seed. With 10 s for register repair: 4,096 to 4,052;
with 120 s: 4,048. The longer setting made 6 of 15 unfit sets fit but cost about 70 s per puzzle, so it is not worth it. The two runs together
give `own_v24.csv`: 141,878. A long run uses `scripts/own_run.py` (batches, verified, resumable) with 20 s.

### Own-work long run (23-24 Dec)
`scripts/own_run.py`, 864 own programs of 60 writes or more, 150 s each, seed 31, 9.5 hours on 4 cores: 141,878 to **137,836**, 689 improved.
File `own_v25.csv`, SHA-256 starts 83e0b2baffd655c9. The forecast of 131,000 to 135,000 was wrong: it applied the uncooled gain to programs
that the 14 s pass had already shortened. The public column below (22 Dec merge) is for comparison only.

| Length before cooling | Puzzles | Before | After short passes | After long run | Public | Gap | Ties |
|---|---:|---:|---:|---:|---:|---:|---:|
| under 60 | 136 | 3,626 | 3,538 | 3,538 | 3,499 | 39 | 113 |
| 60-99 | 93 | 8,067 | 7,698 | 7,542 | 7,417 | 125 | 30 |
| 100-139 | 231 | 27,846 | 25,165 | 24,069 | 23,355 | 714 | 65 |
| 140-199 | 284 | 48,410 | 44,001 | 41,995 | 38,139 | 3,856 | 25 |
| 200 and over | 256 | 62,905 | 61,476 | 60,692 | 51,722 | 8,970 | 1 |

94% of the remaining gap is in the 540 programs that began at 140 writes or more.

### 10-minute test and the register limit (24 Dec)
20 random own programs from `own_v25.csv` (sealed and holdout IDs excluded), 600 s, 1 seed:

| Length | Puzzles | Before | After | Public | Improved |
|---|---:|---:|---:|---:|---:|
| 130-189 | 12 | 1,980 | 1,934 (2.3%) | 1,798 | 10 |
| 190 and over | 8 | 1,952 | 1,935 (0.9%) | 1,598 | 2 |

Best of both: `own_v26.csv`, 137,773. Applied to all 242 programs of 130-189 writes (38,659), 2.3% is about 900 writes for about 10 hours.
On 6 of the 8 longest nothing valid and shorter came back. On 5 of those 6 the engine had value sets that did not fit 48 registers; four were
shorter than our program: 0612 286 to 276, 0932 259 to 247, 1000 255 to 236, 0815 240 to 235.
Peak registers in use: 47 or 48 in 99.6% of our programs of 190+ writes, against 31% at 130-189 and none under 130. Public programs of the same
puzzles (190+ group) reach 47 in 86% and still are much shorter, so the limit does not rule out short programs. The engine checks the register fit
only after choosing values. 

**Correction (24 Dec): the register limit is probably not the main obstacle.** A public notebook reports that dropping the limit would shorten the best
public total by only 2, and that 222 of the 255 best public programs using all 48 registers can be reordered to need fewer.

### Why long programs lag (24 Dec)
Share of the best public program's helper values that ours also has: 32% at 60-129 writes, 7% at 130-189, 2% at 190+. Excess over public: 3%, 12%, 18%.
At 190+ we use 213 helper values on average, public 176. Reading: cooling polishes a structure but does not replace it, so long puzzles need better and
more varied starts. Next: a hotter cooling test on the same 20 puzzles (`FR_CFG`, shi=5), then racing many own starts, then a new builder.

### Hotter cooling, same 20 puzzles (24 Dec)
shi=5 against shi=1, 600 s, same seed, value-set sizes before register fitting: under 190 writes (12) 1,914 against 1,934, 5 better and 5 worse;
190+ (8) 1,892 against 1,894. No clear average difference. One puzzle (scored_0925) went 130 to 113 only with the hot start, so repeated
varied attempts look more useful than one longer attempt.

### DAgger with a wide action space (24 Dec, in progress)
Plan: `docs/plans/2026-12-24-feat-dagger-wide-builder-plan.md`. 48 validation puzzles, 16 per length band; none sealed.

**Builds before cooling (48 puzzles):** old trained builder pi7 9,290; new builder untrained 9,944; after round 0 training 9,501; after the first
DAgger round 9,422; rounds 2 and 3 no better (9,431, 9,485). Loop stopped by the plan's rule. Three losses compared on the same labels: pairwise 9,501,
best-choice softmax 9,538, expected cost 9,726. The expected-cost loss I had preferred was the worst.

**Do starts matter after cooling?** 45 puzzles, 40 s each, value-set sizes. The last two arms ran partly while other jobs loaded the machine.

| Length | Puzzles | Our uncooled programs | pi7 | New, untrained | New, round 0 |
|---|---:|---:|---:|---:|---:|
| under 130 | 16 | 1,754 to 1,575 | 2,086 to 1,602 | 2,105 to 1,589 | 2,118 to 1,580 |
| 130-189 | 16 | 2,804 to 2,583 | 2,976 to 2,582 | 3,179 to 2,676 | 3,087 to 2,603 |
| 190 and over | 13 | 3,180 to 3,063 | 3,366 to 3,138 | 3,689 to 3,372 | 3,439 to 3,197 |

Under 190 writes cooling removes nearly all of the difference between starts; at 190+ a good part stays. A 1% longer start costs about 0.18% after cooling overall.

**Direct weight search (CMA-ES, no teacher, same weights plus the 7 cost-model weights):** 9,422 to 8,969 in 27 minutes, best of 15 checks on the
validation puzzles. This, not DAgger, brought the builder below pi7 (9,290). **Group search** (8 partial programs, 3 extensions each, about 3 s of CPU per puzzle
with the tuned weights): 8,700.

**Cooled again, 45 puzzles, 40 s, value-set sizes, new seed for every arm:** our own starts 7,197; group search 7,163 (-0.76 +- 1.03 per puzzle, 17 better, 21 worse);
tuned builder alone 7,232. Best of two runs: own + own 7,143, own + group search 7,087 (-1.24 +- 0.90 per puzzle). Not significant, and half of the 56 writes
is one puzzle: scored_0805 went 137 to 109. At 190+ writes only 7 of 13 group-search results fitted 48 registers (own starts: 10 of 13).

**Ten minutes per puzzle, 20 puzzles (19 of them in the pool used to tune the weights), checked programs, start = `own_v25`:**

| Length | Puzzles | Start | Continue 600 s | Continue hot 600 s | One new build, 150 s | Four new builds, 600 s |
|---|---:|---:|---:|---:|---:|---:|
| 130-189 | 12 | 1,980 | 1,934 | 1,914 | 1,972 | 1,952 |
| 190 and over | 8 | 1,952 | 1,935 | 1,933 | 1,911 | 1,900 |
| All | 20 | 3,932 | 3,869 | 3,847 | 3,883 | 3,852 |

New builds are better on long programs, continuing is better on medium ones. The long gain comes from 3 of the 8 puzzles.

**Register fitter (`cpp/fit48.cpp`, our own).** On 5 of the 8 long puzzles most or all new results did not fit 48 registers. The engine only accepts an exact fit;
the fitter may drop a value and recompute it later for one more write. It returns all six of our known long programs at their own length, and gives checked
programs for all five puzzles: scored_1000 255 to 245, scored_0932 259 to 250 (the engine alone had already found 244 there), none shorter on the other three.

Own-work total after merging these tests and the hot-cooling test: 137,773 to 137,630.

**Final test (U5), 48 test puzzles, used once, 300 s of CPU per puzzle for each arm, checked programs, start = `own_v27`, never worse than the start:**

| Length | Puzzles | Start | Continue 300 s | Two new builds | Two new builds + fitter | New minus continue, per puzzle | Better / worse | Best of all |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| under 130 | 16 | 1,540 | 1,529 | 1,517 | 1,517 | -0.75 +- 0.90 | 3 / 3 | 1,513 |
| 130-189 | 16 | 2,600 | 2,553 | 2,554 | 2,554 | +0.06 +- 0.61 | 4 / 7 | 2,540 |
| 190 and over | 16 | 4,017 | 3,993 | 3,994 | 3,952 | -2.56 +- 1.54 | 7 / 2 | 3,941 |
| All | 48 | 8,157 | 8,075 | 8,065 | 8,023 | -1.08 +- 0.63 | 14 / 12 | 7,994 |

New builds save 134 writes, continuing saves 82. The direction at 190+ was predicted in the plan; no band is significant on its own (1.7 standard errors at 190+).
Without the fitter, new builds only equal continuing at 190+ (3,994 against 3,993). The planned test gave the fitter only to the new builds, so afterwards
we ran it (15 s) on the continued results that did not fit as well: continue 3,981 at 190+ (36 saved, new builds 65; -1.81 +- 1.25 per puzzle), 8,063 overall
(94 saved, new builds 134; -0.83 +- 0.55). So builder and fitter both contribute, and the lead is smaller than the planned test shows.
By the rule written before the test, production uses new builds at 190+ and under 130, and continued cooling at 130-189 (47 against 46 writes saved: a tie).
Production queue: `scripts/dag_prod.sh`. Own-work total after merging the test: 137,584 to 137,421. A 5-second smoke test of the production script on the 27 programs of 290+ writes saved 52 more: 137,369 (`own_v30`), the start of the production run.

**Can the final choice be learned?** 15,779 labelled states, 5-fold split by puzzle: gradient boosting (regression and LambdaRank) changes the
cost per decision by -0.003 +- 0.006 and +0.002 +- 0.008 against the search cost alone. No signal with these features.

### Learning from cooled programs (24 Dec)
Plan: `docs/plans/2026-12-24-feat-learn-from-cooling-plan.md`; papers: `docs/plans/frontier/LITERATURE.md`.

**Value survival can be predicted on unseen puzzles.** 198 production runs, 154 puzzles, 41,417 values, 48% survive cooling. AUC within a run, five folds by puzzle:
logistic 0.786, boosted trees 0.821, graph network 0.861 (network minus trees +0.041 +- 0.002).

**Bonuses for predicted survivors do not steer the builder.** Two builds of a puzzle share only about 19% of their non-target values. With bonuses the expected number
of survivors on 48 validation puzzles is 3,968 against 3,960. Stronger bonuses (12 puzzles) only make builds longer. Dropped before cooling.

**Ceiling: does the start matter?** 24 training puzzles, 5 builds, 2 cooling seeds, 40 s. Start effect = covariance between the two seeds.

| Puzzles | Cooled sd within a puzzle | Start effect sd (90% interval) | Share | Perfect choice of 5 saves |
|---|---:|---:|---:|---:|
| 12 shorter | 3.03 | 0.70 (0.00-1.46) | 5% | 0.82 |
| 12 longer | 3.13 | 2.64 (2.17-3.10) | 71% | 3.07 |
| All | 3.08 | 1.93 (1.43-2.39) | 39% | 2.25 |

**Choosing the build to cool,** same data, saving per puzzle against a random build: shortest build 1.44 +- 0.41; lowest waste expected by the network
0.50 +- 0.46. Correlation with cooled length: build length +0.54, network waste +0.23. **The simple rule beats the network.**

**Teach on small and medium puzzles, use on long ones (owner's idea).** Teacher: our cooled programs. For any state S of the builder, S plus the values V of a cooled program
always completes the puzzle, so each option has a cost: the values it adds outside V (`dagb expert`, `scripts/exp_sets.py`, `scripts/exp_fit.py`). 676 training and validation puzzles, 1,287 programs.

- **Ceiling.** Always taking the teacher's best option among 8 gives raw builds of 2,531 / 2,405 / 4,016 writes (validation, under 130 / 130-189 / 190+) against 2,550 / 2,399 / 4,020 without
  a teacher. Even a perfect student of this teacher would not build shorter programs. With 48 or 400 options it is little better (6 puzzles per band).
- **Why.** On six small puzzles, in 104 of 250 decisions the cooled program makes the value from parts that are both missing, at least one of them several steps away; in 52 more the value
  is not in the cooled program at all. The builder works back from a target with one part already owned, so it cannot propose those moves.
- **Transfer.** Change in wasted values per decision against today's choice (negative is better), model trained on 474 small and medium puzzles:

| Model | Unseen small (19) | Unseen medium (13) | Unseen long (76) |
|---|---:|---:|---:|
| Linear, 26 old numbers | -0.046 +- 0.034 | -0.068 +- 0.063 | +0.029 +- 0.016 |
| Linear, plus 14 about open targets | -0.049 +- 0.031 | -0.063 +- 0.060 | +0.011 +- 0.017 |
| Boosted trees, 40 numbers | -0.121 +- 0.025 | -0.122 +- 0.073 | +0.007 +- 0.018 |
| Boosted trees, trained on 94 long puzzles | -0.066 +- 0.024 | -0.043 +- 0.051 | +0.016 +- 0.012 |

  What is learned on small puzzles helps on small puzzles and not on long ones. Training on long puzzles does not help there either. Raw builds with the linear weights
  trained on small and medium: 2,560 / 2,386 / 4,069, so slightly worse on long.
- **Verdict:** closed for this builder. It could only be reopened with a builder that adds helper values forwards, which has thousands of options per step.

Correction: from production pairs (one 135 s cooling per build) we first read that build length hardly predicts cooled length (correlation 0.18 on 110 puzzles). That
number is diluted by cooling luck and by shorter puzzles; at 190+ it was 0.28 with slope 0.55. Build length does matter on long programs. The ceiling test
used 40 s, and the effect may be smaller after longer cooling.

**More building, less cooling, at equal CPU** (56 long training and validation puzzles, none sealed, about 144 s per puzzle in each arm, value sets before the register fit):

| Arm | Build, s | Cool, s | Raw build | After cooling | Per puzzle against A | Better / worse |
|---|---:|---:|---:|---:|---:|---:|
| A: one search of 8 states (production) | 9 | 135 | 13,842 | 13,442 | | |
| B: shortest of 6 such searches | 56 | 88 | 13,695 | 13,389 | -0.95 +- 0.53 | 28 / 20 |
| C: shortest of 4 searches of 24 states | 102 | 41 | 13,587 | 13,344 | -1.75 +- 0.44 | 33 / 15 |

C is adopted for long programs in production. C is also the arm with the most building, so the best split may lie further out; not tested. One cooling seed per puzzle. Shorter puzzles were not tested.

**Slices of long programs (gate S1): not passed.** 19 long programs, start = our best (4,562 values), 120 s of CPU per puzzle in each arm, value sets before the register fit (`scripts/win_cool.py`):

| Arm | Values after | Saved per puzzle | Against whole program | Better / worse |
|---|---:|---:|---:|---:|
| Whole program, 1 x 120 s | 4,513 | 2.58 | | |
| Half slices, 4 x 30 s | 4,540 | 1.16 | +1.42 +- 0.55 | 1 / 10 |
| Quarter slices, 8 x 15 s | 4,555 | 0.37 | +2.21 +- 0.57 | 0 / 12 |

A quarter of one of our programs can hardly be improved while the rest is fixed: what is left to gain needs changes across the whole program. Slices are not used in production.

**Builder against solver from part-built states (gate S2), 19 long puzzles** (`scripts/tail_test.py`; mean number of values; solver = 20 s of cooling, builder = shortest of 4 group searches):

| State taken from | Left to build | Original | Solver | Builder | Builder - solver |
|---|---:|---:|---:|---:|---:|
| Our best programs | 1/4 | 59.9 | 59.8 | 68.3 | 8.5 +- 0.9 |
| | 1/2 | 119.9 | 119.3 | 131.2 | 11.9 +- 1.9 |
| | 3/4 | 180.2 | 179.3 | 190.5 | 11.2 +- 2.4 |
| | all | 240.1 | 238.1 | 244.3 | 6.2 +- 1.4 |
| The builder's own builds | 1/4 | 61.7 | 59.7 | 60.9 | 1.2 +- 0.4 |
| | 1/2 | 123.4 | 120.3 | 122.0 | 1.7 +- 0.7 |
| | 3/4 | 184.8 | 180.7 | 183.1 | 2.4 +- 0.8 |
| | all | 246.5 | 241.6 | 244.3 | 2.7 +- 0.8 |

**Is it the choice or the list of moves?** Same subtasks from our best programs, one build without search, own choice against a perfect teacher (the solver's finish):

| Left to build | Solver | Own choice | Teacher, 8 options | Teacher, 48 options |
|---|---:|---:|---:|---:|
| 1/4 | 59.8 | 70.9 | 68.9 | 68.2 |
| 1/2 | 119.3 | 136.5 | 135.2 | 132.7 |
| 3/4 | 179.3 | 196.7 | 196.5 | 193.5 |
| all | 238.1 | 253.1 | 252.8 | 251.4 |

Better choices close about a fifth of the gap at most; the rest is moves the builder never proposes. Training the builder's choice on subtasks (gate S3) is therefore not started.

**Useful helpers can be recognised, a little** (`scripts/helper_pool.py`). A cooled long program holds about 94 values that were not in its build (56 puzzles, 112 runs). 47% are one step from the build, 19% can be
reached in two or more ways; that pool of about 1,440 values is where the cooling engine draws its new helpers, uniformly. On unseen puzzles the 100 best of a tree model hold 5.1 useful values, against 1.3 for random picks.
A simple additive model, fast enough for the engine, would draw useful values 1.56 times as often. Offline numbers from the start of the cooling only; the equal-time cooling test is `scripts/prior_test.py`.

**Learned helper choice in cooling (gate H1): not passed.** 19 long puzzles not used for fitting, same builds, 40 s, seeds 41 and 42, value sets before the register fit:

| Helper choice | Sum of 38 runs | Per puzzle against uniform | Better / worse |
|---|---:|---:|---:|
| Uniform (the engine's rule) | 9,152 | | |
| Best of 4 draws by the model | 9,175 | +0.61 +- 0.59 | 6 / 8 |
| Best of 16 draws by the model | 9,189 | +0.97 +- 0.40 | 5 / 12 |

Guiding the draw makes programs longer, more so with stronger guidance. The offline number (useful helpers drawn 1.56 times as often) did not carry over. Not examined why; the labels come from the start of the
cooling only, and the time cost of scoring was not measured separately. H2 (repeating with labels from guided cooling) is not started, and the learning line is closed as planned.

**Production, long programs:** 136,873 to 136,772 by merging the equal-time test, then 136,576 after the last 131 long programs with four wide builds each.

**Production queue finished, 25 Dec 11:49 UTC: 136,576 to 135,204** (`scripts/dag_prod.sh`; 1,000 programs replayed with `check_program`, 346 shorter, 0 longer):

| Stage | Programs | Total after | Writes saved |
|---|---:|---:|---:|
| 130-189 writes, continued cooling, 300 s | 244 | 135,884 | 692 |
| 60-129 writes, new builds, seed 3 | 405 | 135,589 | 295 |
| 60-129 writes, new builds, seed 4 | 405 | 135,421 | 168 |
| 190+ writes, four wide builds, seed 5 | 226 | 135,204 | 217 |

At the owner's request no further methods are tried after this run. Not tested: a larger share of building than 102 s of 143 s on long programs, and wide builds on programs under 190 writes.

## 4. Closed
The three searches in section 1, our triwalk copy, short polishing of public programs, and slow cooling from our own starts.

## How to run
`scripts/pub_merge.py`, `scripts/fr_triwalk.py` and `scripts/fr_cool.py` describe their arguments. Engine sources and binaries are kept outside
git; download them from the datasets `goodpjw2008/santa-2026-dag-lns-programs` and `fleongg/santa-2026-slow-cooling-engine-and-programs`,
read them, and run them with `unshare -rn`. Every result is replayed with `santa.verify.check_program`.
