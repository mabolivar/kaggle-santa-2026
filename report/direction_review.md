# Direction review: where the remaining gap is, and what could give ≥ 20%

Date: 2026-12-16. **Status: complete (steps 1–5).** Nothing was submitted. No public solution file or notebook
code was read; "public" numbers are the aggregates already printed in `gap_analysis.md` and the history summary
in `public_notebooks.md` §0.

Scripts: `scripts/decompose.py`, `scripts/counting_floor.py`, `scripts/structure_scan.py` (pure Python + numpy,
one process each). Probes and raw outputs: `/tmp/claude-0/s/919499637705/scratchpad/dir/` (`probe4.py`,
`sqrtprobe.py`, `cluster2.py`, `dec30.json`, `dec_other.json`, `struct.json`).

## 0. Verdict

- **≥ 20% is not reachable with the current direction, and I see no experiment set whose expected gains add up
  to it.** 0.8 × 152k = 121.6k is 2.8k *below* the merged public frontier (124.4k). No rigorous impossibility
  argument exists, because the leaderboard top (119.8k) is an existence proof. The argument here is from
  measurement: the levers that are left sum to about 5–10% (§5), so the expected end point is 137–145k.
- **The current direction has run out in three measured ways.**
  1. *Per-target moves are closed.* Given the rest of the program, no target in 70 puzzles can be re-derived
     with ≤ 3 new values more cheaply than it is now (slack 0 after LNS; exhaustive search). At 4 new values, 0 of
     16 sampled targets have a derivation (§1, §4).
  2. *Pool size has saturated.* With unlimited registers, split_beam plans 8,432 / 7,659 / 7,100 / 6,865 / 6,728
     values for K = 44 / 64 / 96 / 128 / 192. The step from 128 to 192 is worth 2.0%. Fixing the register squeeze
     at larger K is a small experiment, not the path.
  3. *The oracle is not the limit.* Already measured in `split_beam.md`: 27% better prediction, no gain.
- **Where the gap is.** In the joint choice of the non-private values, which are 56–78% of a program. For the
  independent family (36% of our total, statistically indistinguishable from random targets, §3) there is no
  structure to recover and, by symmetry, no "good basis" to select: what is left is search effort per instruction
  (multi-target rebuilds, more lineages). For the other families, 19% of targets are followers in a
  two-term-relation component, which is the one non-generic lead (§3, experiment 3).
- **User's ideas.** (a) roots: dominated, measured 1 win of 1 instruction in 80 targets; (b) `t = b·q ± c` from the
  live set: already exhausted by `value_lns` (slack 0); (c) Dijkstra-style exact search: exact per-target given
  the rest is done here and finds nothing, exact whole-program is out of reach, the useful place is exact arc
  costs for a relation arborescence; (d) neither the oracle nor the per-target move set: the joint (multi-target)
  move set.

## 1. Basis / marginal decomposition (30 split_beam test puzzles)

Script: `scripts/decompose.py` (pure Python + numpy, one process). Programs: `submissions/v16.csv` and the
`ctg="bits"` split_beam run of `split_beam.md` (raw 6,901 and + 30 s LNS 6,727; the 4 shard files only cover 26 of
the 30 ids, so the saved 30-puzzle run was used). Every program was replayed with `check_program`.

Definitions, per program (value DAG, first recipe per distinct value):

- **private cone pc(t):** the values that become dead when target t is no longer required. Private cones are
  disjoint, so `program = shared + Σ pc(t)`. A target that is itself an operand of a needed value has pc = 0.
- **shared ("basis"):** everything else, i.e. every value needed by ≥ 2 targets.
- **exact marginal m(t):** the exact minimum number of new values that derive t from W = all program values outside
  pc(t), searched exhaustively over every expression with ≤ 3 new values (all four operations, both operand
  orders, squarings and doublings of new values included). If m(t) < pc(t), the program can be shortened at
  once by re-deriving t.

| 30 puzzles, 907 targets | v16 | split_beam raw | split_beam + LNS |
|---|---:|---:|---:|
| instructions | 7,474 | 6,901 | 6,727 |
| distinct values (28 rebuilds in raw) | 7,474 | 6,873 | 6,727 |
| **shared (basis)** | **5,808 (77.7%)** | 3,830 (55.7%) | **3,799 (56.5%)** |
| **Σ private cones** | **1,666 (1.84 / target)** | 3,043 (3.36) | **2,928 (3.23 / target)** |
| targets with pc = 0 (used as an operand) | 374 | 182 | 169 |
| targets with pc ≥ 5 (values they hold) | 113 (795) | 289 (1,851) | 263 (1,661) |
| **proven slack Σ (pc − m) over targets with m ≤ 3** | **1** | 9 | **0** |
| instructions before the first target | 1,873 | 561 | 1,032 |
| mean / median instructions per later target | 6.4 / 4 | 7.2 / 7 | 6.5 / 5 |
| helpers reaching 1 / 2–4 / ≥ 5 nearest targets | 1,734 / 1,613 / 3,220 | 2,662 / 1,479 / 1,825 | 2,475 / 1,442 / 1,903 |
| helpers with one direct consumer | 53.8% | 54.6% | 52.3% |
| target bits per instruction | 5.74 | 6.21 | 6.38 |

On the 10 worst-excess puzzles (315 targets, 18,092 target bits; public total 2,450 from `gap_analysis.md` §2.3):

| | instructions | shared | Σ pc | pc / target | bits / instruction |
|---|---:|---:|---:|---:|---:|
| v16 | 3,548 | 2,953 | 595 | 1.89 | 5.10 |
| split_beam + LNS | 2,971 | 1,636 | 1,335 | 4.24 | 6.09 |
| public (aggregate only) | 2,450 | | | | 7.38 |

**Readings**

1. **Given the rest of the program, every target is already finished optimally up to 3 new values.** The proven
   slack is 1 instruction in v16 and 0 in split_beam + LNS (9 in the raw program, which LNS removes). The same
   holds on 40 random non-independent puzzles of v17 (5,845 instructions, 1,174 targets): slack 0, shared 66.9%,
   1.65 private values per target. So a per-target move of the
   kind "rebuild t from the live value set with ≤ 3 new values" has nothing left to find. That covers the user's
   move `t = b·q ± c` with q one operation from the value set. `value_lns` is doing its job.
2. **The two lineages are two different answers to the same facility-location question, and neither is the public
   one.** v16 buys a very large shared part (78%) and then pays 1.84 per target. split_beam buys a much smaller one
   (56%) and pays 3.2 per target. The 747 instructions split_beam saves are **−2,009 shared, +1,262 private**.
3. **"Shared" in v16 is mostly chains, not hubs.** 374 of 907 targets are operands of other values, and half of the
   helpers have a single consumer in all three programs. A helper is "shared" because the chain it sits on feeds a
   target that feeds another target, not because it was chosen to serve many targets.
4. **The private part cannot hold the 18% gap.** Its floor is 907 (one instruction per target). Even if every
   target with pc ≥ 5 in split_beam + LNS were finished in 4, the saving would be at most 609 (9.1%) on these 30;
   on the 10 worst puzzles the gap to public is 521 and Σ pc is 1,335.
5. **Decision.** The remaining gap is in the joint choice of the non-private values (which shared values exist and
   what each one costs), not in the last ≤ 3 instructions of a target. But it is not a clean "choose a basis,
   then price targets independently" problem either: the non-private part is 56–78% of the program and is itself
   built from chains. The useful scalar is **target bits per instruction**: 5.1 (v16) → 6.1 (split_beam) → 7.4
   (public) on the hardest puzzles. §2 gives the counting ceiling for that number.


## 2. Counting floor (heuristic, not a proof) and what it implies

**Model** (`scripts/counting_floor.py`, same argument as `exactness_analysis.md` §3.3, recomputed for the scored set).
Targets are drawn uniformly from a range of size R. A program of length L has at most Π (2m² + 1)·e outcomes
(m = defined registers ≤ 48, e = 48 destination choices once full) and covers at most C(L + k, n) target sets, so
all but a 2⁻¹⁰ fraction of instances need `Σ log2(capacity) + log2 C(L+k, n) ≥ log2 C(R, n) − 10`.

- Variant A keeps the destination factor (17.8 bits per instruction). This is the valid count.
- Variant B drops it (12.2 bits per instruction, the "value set" view). It is not a bound; it is where a method
  that ignores which value is evicted would stop.
- It is a statement about almost all random instances. It certifies nothing for one puzzle, and it says nothing
  for structured targets. §3 shows that only the independent family (identified by a start > 40) fits the model,
  so only that row is a floor.

| 242 independent puzzles, 6,809 targets, 318,176 target bits | instructions | per target | bits / instruction |
|---|---:|---:|---:|
| counting floor A (R = largest target) | 20,616 | 3.0 | 15.4 |
| counting floor B | 25,063 | 3.7 | 12.7 |
| public (241 puzzles by the `gap_analysis` classifier) | 43,643 | 6.5 | 7.3 |
| v17 | 55,627 | 8.2 | 5.7 |
| v16 | 58,033 | 8.5 | 5.5 |

For the other 758 puzzles (20,089 targets, v17 101,255) the only valid floors are the trivial one and the
28.9k / 29.8k bounds of the earlier reports.

Whole set, 995,267 target bits (bits per instruction is only a yardstick outside the independent family):

| | total | bits / instruction |
|---|---:|---:|
| v17 | 156,882 | 6.34 |
| v18 (projected) | ≈ 152k | 6.55 |
| public best | ≈ 124.4k | 8.00 |
| −20% from 152k | 121.6k | 8.18 |
| leaderboard top | ≈ 119.8k | 8.31 |

**Implications**

- **The floor does not forbid 20%.** On the independent family the best known programs are about 2× the counting
  floor and we are 2.7×. Nobody is near it, so the floor gives no reason to stop and no target to aim at.
- **No rigorous impossibility argument is feasible.** 119.8k exists on the leaderboard and is below 121.6k. Provable
  per-puzzle bounds stay within 11% of the trivial one (`exactness_analysis.md`).
- **Why everybody sits near 6–8 bits per instruction.** A plan of the form `t = A·B ± r`, with r planned the same
  way, spends two instructions per level and chooses two leaves, so it clears about log2 K bits per instruction for
  an effective pool of K values: 7 bits at K = 128. That is the β = 7 that split_beam calibrated by itself, and it
  is what the K sweep shows up to 128. Above that the sweep flattens (−2.0% from 128 to 192 with unlimited
  registers), so the pool is no longer the lever.
- **20% needs 8.2 bits per instruction on average, i.e. +25% over v18.** That is more than the whole gain from
  v16 to v18 (+5.8%) again four times over.

## 3. Planted structure

`scripts/structure_scan.py`, calibrated on the 200 labelled practice puzzles and against a null (each target
replaced by a random integer of the same bit length). Per target:

- **rel2:** a two-term relation `q·t − p·u = e` with another target or start u, found from the continued-fraction
  convergents of t/u; flagged when log2 min(t, u) − log2 q − log2 |e| ≥ 16 (q ≤ 2²⁰). It covers exact multiples,
  near pairs and `t = k·u ± r`.
- **rel3:** `t = u ± w ± e` or `t = u·w ± e` with |e| at least 20 bits below t.
- **gcd:** gcd(t, u) ≥ 2¹² without one dividing the other.
- **d ≤ 3:** t is derivable from starts ∪ other targets with ≤ 3 new values (exhaustive).

| group | targets | mean bits | rel2 | rel3 | gcd | d ≤ 3 | rel2 in null |
|---|---:|---:|---:|---:|---:|---:|---:|
| practice independent | 1,307 | 49.9 | 0.9% | 0.0% | 0.2% | 0.0% | 0.8% |
| practice shared | 1,428 | 36.0 | **53.4%** | 14.5% | 10.1% | 8.0% | 0.1% |
| practice mixed | 1,356 | 43.2 | **21.2%** | 5.5% | 2.5% | 1.5% | 0.7% |
| practice multiplicative | 1,161 | 23.3 | 5.2% | 1.6% | 7.7% | 10.8% (null 8.1%) | 0.2% |
| scored, start > 40 (independent) | 6,809 | 46.7 | 0.7% | 0.1% | 0.5% | 0.0% | 0.3% |
| scored, other | 20,089 | 33.7 | **28.0%** | 8.0% | 7.7% | 7.1% | 0.6% |

Components of the rel2 graph (`cluster2.py`; a component of size s has s − 1 "followers"):

| group | targets in a component | followers | mean size | targets in components of ≥ 5 |
|---|---:|---:|---:|---:|
| practice shared | 53.4% | 38.0% | 3.5 | 21.9% (28 of 51 puzzles have one) |
| practice mixed | 21.2% | 13.3% | 2.7 | 3.2% |
| practice multiplicative | 5.2% | 2.8% | 2.2 | 0% |
| scored, other | 28.0% | **19.2% (3,860 targets)** | 3.2 | 8.9% (154 of 758 puzzles) |

**Findings**

- **Independent = random.** Every test equals its null on practice and on the scored set. The family holds 36% of
  our total and 37% of the gap to public. Structure recovery cannot touch it.
- **Shared and mixed carry strong pairwise relations.** The summed relation score is 19% of all target bits in
  the scored non-independent puzzles (34% in practice shared). This is the planted "hub ± small, k·hub ± small"
  structure.
- **Multiplicative shows little that pairwise tests can see.** Its targets are small (23 bits), where random
  numbers are already smooth and close to each other; our gap to public there is the smallest (15%).
- **Are we already using it?** Partly. On 40 random non-independent puzzles the ≤ 3-value slack is 0, so every
  relation that can be used *given the rest of the program* is used. What is not measured is whether the rest of
  the program is organised around the components. A suggestive number only (it charges shared work to whichever
  target appears next): in v17 a flagged target is followed after 5.2 instructions on average, an unflagged one
  after 5.0; below 40 bits flagged targets are not cheaper at all (4.7–5.8 against 4.5–5.3), above 40 bits they are
  (4.6 against 6.0–7.1). A follower whose relation saves 23 bits of a 38-bit target should cost about 2–3.
- **What is not detectable.** Targets of the form `a·b + e` with half-size hidden factors shared between targets
  give no signal in any pairwise test once e is more than a few bits, so a null result does not exclude that kind
  of planting. The counting comparison in §2 (public at 2× the floor) gives no sign that anybody exploits one.

## 4. Dijkstra, A*, hyperpaths: what they can and cannot do here

| Formulation | Exact for | Why it does not solve the problem | Status |
|---|---|---|---|
| **State = set of live values**, arc = one instruction, unit cost. Plain shortest path. | the whole puzzle | Out-degree ≈ 2·48², depth 100–300. A* needs an admissible heuristic; the best one known is within 11% of "one per target", so nothing is pruned. | Exact on the 16 tiny puzzles (already optimal). Useless elsewhere. |
| **AND/OR hypergraph over values**, hyperarc (a, b) → v with cost 1; shortest hyperpath (Knuth's Dijkstra). | the cheapest *tree* for one target | Tree cost counts a value once per use. Sharing makes the true cost non-additive (it is a directed Steiner problem on a hypergraph), so the hyperpath over-prices hubs and steers away from sharing. | This is the pricing step of `colgen.py`: −0.12%. |
| **Marginal cost of one target given a fixed value set W** (W costs 0): breadth-first over ≤ d new values. | one target, given W | Valid for one target at a time; the sum over targets is not a bound and not a plan. Cost grows as \|W\|^(2d). | Done here for d ≤ 3 (numpy, about 0.2 s per target): slack 0 after LNS in 70 puzzles. d = 4 (two of three shapes, `probe4.py`): 0 hits in 16 targets with a private cone ≥ 5, 13–86 s each. d ≥ 5 is out of reach exhaustively (≈ 2⁵⁰ expressions). |

So an exact per-target search is not a lever: at the depth we can afford it confirms the programs are locally
optimal, and at the depth where it could help (5–7 new values) it is not exact any more: it becomes split_beam.
Where exact search *is* useful:

1. **A regression check for LNS.** `decompose.py` certifies "no single target can be rebuilt with ≤ 3 new values".
   Any future LNS change must keep the slack at 0. The raw split_beam programs have 9.
2. **Exact arc costs c(t | u) for the relation components of §3** (≤ 3 new values from starts, a small palette
   and one other target). With those, the choice of parents is a minimum-cost arborescence (Edmonds), which is the
   one place where a shortest-path style algorithm is exact for a sub-problem that matters (experiment 3).
3. **Pricing a candidate helper H** as `c(H | W) − Σ_t max(0, pc(t) − m(t | W ∪ {H}))`. This is the
   facility-location move with exact marginals. It only makes sense for structured puzzles: for random 59-bit
   targets the two-step backward sets (about 2²¹ values each) of two targets intersect with probability about
   2⁻¹⁶, so no helper serves two random targets at shallow depth.

**On "facility location".** The clean model (open a basis, then each target pays its own marginal) does not
describe these programs: the non-private part is 56–78% of the instructions and is built from chains of its own.
The integer master over whole cones was tried (`column_generation.md`, recombination gain 0). The limit there was
the candidate set, not the master.

## 5. Ranked experiments

Gains are in % of the 152k total. They overlap; do not add them. The 20% target needs −30.4k.

| # | Experiment | Expected gain | Cost | Kill criterion | Evidence |
|---:|---|---|---|---|---|
| 1 | **Multi-target ruin and recreate with split_beam as the repair.** Destroy the private cones of 3–6 targets (15–40 values, chosen by shared operands), re-plan them with `plan_target` against *all* remaining values as a cost-0 pool, squeeze, accept on ≤. Run inside the LNS loop after the ≤ 3-value moves stall. | 2–5% | 1–2 days of code; 2–4 CPU-min per puzzle | On the 30 puzzles, 120 s per puzzle gives < 1.5% beyond 120 s of the current LNS → stop. | Single-target neighbourhoods are closed (slack 0), yet two lineages 10% apart exist for the same puzzle, so better programs are only reachable by moves that change several targets at once. The pool for the repair is 250–300 values instead of 128. |
| 2 | **More split_beam lineages, per-puzzle minimum.** Vary seed, target order (cheapest first / largest first / random), K ∈ {96, 128, 160}, β ∈ {6, 7, 8}; LNS only on the best two per puzzle. | 1.5–3% | No new code; 8 raw lineages ≈ 20 CPU-h for the 634 puzzles | On the 30 puzzles the minimum over 8 raw lineages is < 2% below one lineage → stop. | Minimum of 2 lineages −0.7%, of 3 −1.1% (`split_beam.md`). The curve has to keep falling to pay. |
| 3 | **Relation-first construction for structured puzzles.** Build the rel2 components, compute exact arc costs c(t \| u) with ≤ 3 new values, take the minimum-cost arborescence per component, build leaders with split_beam and followers along the arcs, then LNS. Per-puzzle minimum with the current program. | 1–3% (ceiling: 3,860 followers × 1–2 instructions ≈ 2.5–5%) | 1 day of code; seconds per puzzle | On 20 practice `shared` puzzles (38% followers) the result after 30 s LNS is < 3% below the same pipeline without it → stop; do not run on the scored set. | 19% of non-independent targets are followers with a relation worth 23 bits; flagged targets below 40 bits are currently no cheaper than unflagged ones. Weakest evidence of the four: the slack-0 result says the relations are already used locally. |
| 4 | **Register-aware pool at K = 160–192.** Evict by last planned use, not LRU, so the squeeze stays exact. | ≤ 1.3% | half a day | Fewer than 25 of 30 exact squeezes at K = 192, or planned values above 6,750 → stop. | Ceiling measured: 6,865 → 6,728 planned values (−2.0%) on ≥ 30-bit puzzles, which hold 66% of the total. |
| 5 | **Root moves** `t = s² ± c` (user's idea a). | ≈ 0 | done | Killed by measurement, below. | |
| 6 | **Exact per-target search / b·q ± c rebuild** (user's ideas b and c). | ≈ 0 | done | Killed by measurement, below. | |

**Order.** 2 first (no code, tells us the per-puzzle variance, which also bounds what 1 can find), then 1, then 3
on practice only. Skip 4 unless 1 and 2 both fail.

**Sum.** Optimistically 1 + 2 + 3 + 4 give 5–10% with overlap, i.e. 137–145k. The shortfall to 121.6k is at least
15k. The public route from a 146.5k single constructor run to 124.5k took about four weeks of pooled work
(per-puzzle merging of 200+ sources, hundreds of core-hours and a GPU, per `public_notebooks.md` §0). We are
at the constructor level of that history. I would put the chance of ≥ 20% from our own lineages before the
deadline below 5%, and plan for 8% ± 3.

### Verdicts on the user's ideas

**(a) Going backwards with roots, `t = s² + c`.**
- *Argument.* A squaring uses one leaf twice, so there is nothing to choose: s must be ⌊√t⌋ (or next to it) and c
  is then an arbitrary number of half the size. Two instructions turn one b-bit problem into two b/2-bit problems.
  A product `A·B` with A and B picked from the pool spends the same two instructions and clears 2·log2 K bits by
  selection. k-th roots are worse (c has b·(k − 1)/k bits).
- *Measurement* (`sqrtprobe.py`, 80 targets with a private cone ≥ 5 in split_beam + LNS, s ∈ {⌊√t⌋, ⌊√t⌋ + 1},
  both parts priced exactly with ≤ 3 new values from all other values): a root plan exists for 16 of 80, it costs
  6–8 (typically 3 + 3 + 2), and it beats the current private cone once, by one instruction.
- *What survives.* Squares of pool values are already candidates (E1 contains x·x). Squaring is the right tool for
  growth at the start of single-small-start puzzles. The 2.4× squaring count in public is a symptom of that
  scaffold, not a descent rule.

**(b) Local-search move `t = b·q ± c`, rebuild a target from the live value set.**
- With ≤ 3 new values this is a subset of what `decompose.py` enumerates. Slack is 0 after LNS on all 70 puzzles
  checked (1 instruction in v16 on 30 puzzles). `value_lns` already performs it.
- With 4 new values: 0 of 16.
- The version that is not exhausted is the multi-target one: one q serving several targets. That is experiment 3
  for structured puzzles; for independent targets counting says such a q does not exist at shallow depth.

**(c) Dijkstra-style exact search.** See §4: exact given W is done and finds nothing; exact overall is out of
reach; use it for arc costs in experiment 3 and as the LNS regression check.

**(d) Oracle, move set or basis?**
- Not the oracle: β = 7 is the measured rate, and a 27% better predictor changed nothing.
- Not the per-target move set: closed at 3, empty at 4.
- Not the pool size: saturated at 128–192.
- Basis selection in the facility-location sense only exists for the structured families (experiment 3). For the
  independent family any basis is as good as any other in expectation, so the only lever is joint re-planning of
  several targets against a larger value set (experiment 1) and more independent attempts (experiment 2).

## 6. Caveats

- The 30-puzzle sample is the split_beam test set: 11 hand-picked worst-excess puzzles, mostly independent and
  50–60 bits. The 40-puzzle check covers the other families for the slack result only.
- The 4-value probe covers two of the three expression shapes (not the pure chain `((p∘c)∘c′)∘c″`) and 16 targets.
- "By symmetry no basis is better" for independent targets is an argument, not a measurement. Experiment 2 tests
  it: if a few lineages differ by much more than 1–2% per puzzle, some pools are better than others and the
  argument is wrong.
- The expected gains are judgement, anchored on: 2 → 3 lineages (−0.7% → −1.1%), the K sweep, and the follower
  count.
