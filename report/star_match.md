# Star matching: forward star over pairs, backward star over single values

Date: 2026-12-15. Code: `src/santa/star_match.py` (new; nothing registered in `policies.py`, no existing file changed).
Scratch scripts and logs: `/tmp/claude-0/s/919499637705/scratchpad/star/` (`probe.py`, `t1.py`, `t2.py`, `selfcheck.py`, `ev.py`, `an.py`, `bench*.py`, `full8b.log`, `full8d.log`, `full24.log`, `exact13.log`, `held8.log`).
Every program was checked with `santa.verify.check_program`: 0 invalid in every run. Times are per puzzle, one single-threaded process on a 4-core machine shared with other jobs (load 5–6.6); wall and CPU seconds are both given.

## 1. Summary

- **Result (every 4th practice puzzle, 50 puzzles; v2 = 12,364).**

| Policy | Total | vs v2 | s/puzzle (wall / CPU) | Peak RSS |
|---|---:|---:|---:|---:|
| v2 | 12,364 | | | |
| mitm_oracle, 8 s (F0–F2) | 11,367 | −8.1% | 3.9 | |
| mitm_oracle, F3 materialised | 10,002 | −19.1% | ~37 | 1.1 GB |
| **star_match, `time_limit=8`** (two runs) | **9,930 / 9,880** | **−19.7% / −20.1%** | 5.2 / 4.8–5.2 (max 7.3) | 0.37 GB |
| **star_match, `time_limit=24`** | **9,596** | **−22.4%** | 16.5 / 16.3 (max 20.1) | 0.37 GB |
| star_match, exact matches only (13-puzzle slice, v2 = 3,013; full method 2,469) | 2,898 | −3.8% | 5.8 / 5.7 | 0.27 GB |
| star_match, 8 s, held-out slice `P[1::4]` (50 puzzles, v2 = 13,368) | 10,463 | −21.7% | 4.4 / 4.4 (max 6.8) | 0.47 GB |

  The mitm rows are the figures from the brief, not re-measured here, and their timings come from a differently loaded machine. At 8 s the result is on par with mitm_oracle's F3 run (within the 0.5% spread between my two runs) at about a seventh of its time; whether it is better needs the 24 s budget.
- No puzzle is worse than v2 in the three runs on `P[0::4]`. On the held-out slice two small puzzles are one instruction worse (48 → 49, 42 → 43), so min(star, v2) = 10,461 there.
- **The literal idea, isolated, does almost nothing.** With stars and exact matching only (no residual move, every backward value of cost ≤ 2 plus diamonds probed against the F3 stream), 2 of 112 targets were matched from four mid-run states, and the policy reaches −3.8% (§4.2). Three quarters of the emitted plans of the full method contain a nearest-value residual step.
- What works is not the form of the brief. Three of its design notes did not survive measurement (§2, §4.2): backward stars are *not* small beyond backward cost 2, exact matches alone are rare, and a hash map is the wrong structure. What does work is the brief's core asymmetry: **the forward F3 is never stored**. It is streamed, and each streamed value is located by binary search in one sorted array of backward values of *all* targets. That gives exact matches and, more importantly, the nearest F3 value to every backward value, which drives a batched residual recursion.
- One F3 pass costs about 1 s for a 40-value pool (2–2.5·10⁷ values at ~40 ns each) instead of 18 s to build a sorted F3, and uses no memory beyond the backward table. That makes it affordable to rebuild from the live registers about 3 times per puzzle in 8 s; mitm_oracle prices everything from one frozen pool.

## 2. Design

### 2.1 What was measured before choosing the design

Mid-run states (v2 until 40 values are in the registers), `probe.py`:

| Puzzle (limit) | \|S\| | \|F1\| | \|F2\| | \|F3\| unique | density of F3 at 16 / 24 / 32 / 40 bits |
|---|---:|---:|---:|---:|---|
| practice_0005 (41-bit) | 48 | 2,562 | 136,568 | 7.7·10⁶ | 0.51 / 1.2·10⁻² / 8·10⁻⁵ / 1.6·10⁻⁷ |
| practice_0008 (51-bit) | 45 | 2,322 | 120,088 | 6.8·10⁶ | 0.39 / 7·10⁻³ / 5·10⁻⁵ / 1.5·10⁻⁷ |
| practice_0018 (60-bit) | 48 | 2,248 | 98,057 | 4.7·10⁶ | 0.06 / 3·10⁻⁴ / 6·10⁻⁶ / 1·10⁻⁷ |
| practice_0002 (60-bit, mixed) | 48 | 3,073 | 235,993 | 2.0·10⁷ | 0.56 / 1.5·10⁻² / 1·10⁻⁴ / 6·10⁻⁷ |

(density = fraction of the integers with that bit length that are in F3.)

Consequences:

1. **The forward sets are dense near zero and thin near the targets.** A 16-bit value is in F3 with probability 0.06–0.56; a 40-bit value with probability 10⁻⁷. So a backward value is worth probing in proportion to how *small* it is, and the useful backward moves are the ones that shrink the value. The move that shrinks most is "subtract the nearest forward value". This is why exact meet-in-the-middle alone finds little for 50–60-bit targets (§3.2.1 of `exactness_analysis.md`: 0 of 5 direct splits).
2. **Backward stars are small only up to backward cost 2.** The cost of a step is 1 + (forward cost of the known operand). Measured per target in the same four states (`t2.py`, entries alive after round 0): cost 1 (operand in S): 92–108 values; cost 2 (S∘S and one F1 operand): 13,100–17,900. Cost 3 was not generated in full; counting the same way it needs the F2-operand star (about 3·|F2| ≈ 3–7·10⁵ per target) and the F1∘S chains (about 100 × the F1 star ≈ 10⁶), so of the order of 10⁷–10⁸ values for 30 targets **[estimate]**. So "the backward stars of all targets fit one table" holds for cost ≤ 2 only; beyond that the star must be pruned, and by point 1 the right pruning is "smallest values first".
3. **A hash map answers only "equal". A sorted array answers "nearest".** One binary search of a streamed value v in the sorted backward array Q gives its two neighbours, so the same pass that detects v = q also maintains, for every q, the nearest stream value below and above it. The array for 2,000 values per target (60,000 in total) stays in cache.

### 2.2 Forward side

For a frozen pool S (at most 40 register values):

- F0 = S; F1 = `Planner.P` (one op on two pool values, with parents); F2 = F1 op S in both orders, x+x, x·x, stored sorted with parent arrays (code, a, b). Building F0–F2 takes 20–50 ms.
- F3 = F2 op S, F1 op F1, y+y, y·y is **generated pair by pair in a numba kernel and never stored, sorted or deduplicated** (`_pairs`, `_selfops`). The generator knows the parent pair of every value, so a witness costs nothing: when a value becomes the nearest neighbour of some q, its (code, a, b) is written into q's row.
- Not generated: the level-3 "diamond" shape in the forward direction (it is covered from the backward side, §2.3) and F3 op F3 splits (§5).

### 2.3 Backward side

An entry is (value u, target, backward cost bc, parent entry, code, operand): "if u is available, the target needs bc more instructions". Moves from an entry v:

| Move | New value | Cost |
|---|---|---|
| operand s ∈ S, six inverses (`_bwd`: v−s, v+s, s−v, v/s, v·s, s/v) | u | bc + 1 |
| v = u + u, v = u · u | v/2, √v | bc + 1 |
| operand x ∈ F1, six inverses | u | bc + 2 |
| the same x again (x is already built): w = u ⊖ x | w | bc + 1 (diamond t = x op (x op s); level 0 if w = x) |
| nearest F1 / F2 value x below or above v | \|v − x\| | bc + 2 / bc + 3 |
| nearest F3 value x below or above v (from the stream) | \|v − x\| | bc + 4 |

The brief lists five inverses; six are needed (y = t + x for t = y − x). The last two rows are the residual move of mitm_oracle, generalised: it is applied to every probed backward value of every target in one pass, not to one target at a time.

### 2.4 `match_all`

1. Round 0: every target gets the S star, the F1 star with diamonds, and the S∘S star; every entry is tested against F0–F2 by vectorised membership. A match in F_i prices the target at bc + i.
2. Up to `passes` (3) times:
   - take the live entries (those that can still beat the target's best), at most `qcap` (60,000), the `qcap / #targets` per target with the lowest `bc + bits(u) / 4.5`;
   - stream F3 over them: exact hits are matches at bc + 3, nearest values give residual entries at bc + 4;
   - keep the 12 best residual entries per target as new roots, expand them (S star for all, F1 star for the best 2), test against F0–F2.
3. For each target the best match is rebuilt as an expression node with pool leaves and checked with `replay`; the returned cost is the replayed tree cost (shared subexpressions counted once).

Kernel notes (`bench3.py`–`bench9b.py`): passing nine arrays to the numba probe made each call ~130 ns; packing the table into one (n, 8) array brought it to ~40 ns per streamed value on this 2.1 GHz machine. A float-key bucket index was not faster than the branch-free binary search at |Q| ≤ 20,000; at |Q| = 10⁶ a pass costs ~4× more (cache misses), which is why `qcap` is small.

### 2.5 Policy `solve`

v2 cheapest-next loop, as `mitm_oracle.solve`: every round each remaining target is priced by the Planner from the live registers and by the cached star plan (valid only while all its leaves are still in registers); the cheaper is emitted. Differences from mitm_oracle:

- **Epochs.** The matcher is rebuilt from the 40 most recently used register values whenever the targets emitted since the last epoch have "paid" for one under an even split of the remaining oracle time (85% of `time_limit`). Small pools get an epoch almost every round; a 40-value pool gets about 3 epochs in 8 s and 9–15 in 24 s.
- **Pins.** The current pool is pinned (`PoolMachine.keep`). A cached plan from an older epoch only bounds the new search if its leaves are all in the new pool; without this rule, plans died when their leaves were unpinned and the Planner took over at 13–16 instructions (fixing it: 10,118 → 9,930).
- After `time_limit` the loop degrades to v1 rounds, as elsewhere.

## 3. Correctness

### 3.1 Validity
Every plan is replayed against the pool (`replay`: leaves in the pool, legal operations, positive results ≤ limit) before it is returned, and every program is checked by `check_program`. Witness failures: 0 in all runs. Programs invalid: 0 in every run (50-puzzle runs at 8 s ×3 and 24 s, the held-out 50, and the 13-puzzle variants).

### 3.2 What early stopping proves
Let E be the set of backward entries the algorithm creates and c(e, i) = bc(e) + i the price of entry e meeting forward level i.

- **Claim.** `match_all` returns, for every target, min c(e, i) over all e ∈ E and all levels i it tests (F0–F2 for every entry, F3 for the probed entries).
- **Why pruning is safe.** bc strictly increases along every backward path (each move adds ≥ 1), and forward levels are ≥ 0. An entry with bc ≥ best(t) is dropped; every match through it or its descendants would cost ≥ bc ≥ best(t). An entry is left out of the F3 pass when bc + 3 ≥ best(t), because a stream hit costs at least bc + 3 and a stream residual at least bc + 4. This is the bidirectional stopping rule: stop a direction once frontier cost + the cheapest level still to be met reaches the incumbent. Rounds are not processed in strict order of i + j; the minimum is tracked instead, which gives the same answer as stopping at the first match of an ordered sweep, with the ordering only saving work.
- **Level 3 is exact.** The round-0 moves cover the four level-3 shapes of `exactness_analysis.md` §3.2 (chain, self-op, P×P, diamond). `selfcheck.py`: 40 random pools of 3–6 values, 2,400 targets with brute-force cost 1–3: every target matched at exactly its brute-force cost (0 misses, 0 worse). Before the diamond move was added, 70 of 2,400 were one too high.
- **What is not proved.** Above cost 3 the result is an upper bound, optimal only inside E, and E is cut by heuristics:
  - `qcap` and `roots` keep the entries with the lowest estimated total, not all;
  - the residual move uses only the nearest forward value on each side;
  - the pool is frozen for the epoch, at 40 of the 48 registers;
  - F3 has no diamond shape, and F3 op F3 is not searched;
  - the replayed cost can be lower than bc + i (sharing), so the ranking is by an upper bound.

## 4. Results

### 4.1 Policy runs (50 puzzles)

| Family (puzzles) | v2 | star 8 s | Δ | star 24 s | Δ |
|---|---:|---:|---:|---:|---:|
| independent (8) | 3,067 | 2,364 | −22.9% | 2,246 | −26.8% |
| mixed (13) | 4,225 | 3,283 | −22.3% | 3,169 | −25.0% |
| shared (15) | 3,306 | 2,692 | −18.6% | 2,593 | −21.6% |
| multiplicative (12) | 1,760 | 1,585 | −9.9% | 1,582 | −10.1% |
| tiny (2) | 6 | 6 | 0 | 6 | 0 |
| **Total (50)** | **12,364** | **9,930** | **−19.7%** | **9,596** | **−22.4%** |

| Limit bits (puzzles) | v2 | star 8 s | Δ | star 24 s | Δ |
|---|---:|---:|---:|---:|---:|
| ≤ 30 (3) | 40 | 40 | 0 | 40 | 0 |
| 31–40 (4) | 504 | 464 | −7.9% | 466 | −7.5% |
| 41–50 (19) | 3,854 | 3,271 | −15.1% | 3,235 | −16.1% |
| 51–60 (24) | 7,966 | 6,155 | −22.7% | 5,855 | −26.5% |

| | 8 s | 24 s |
|---|---:|---:|
| wall / CPU s per puzzle | 5.22 / 4.78 | 16.5 / 16.3 |
| max wall s | 7.34 | 20.1 |
| peak RSS | 369 MB | 370 MB |
| epochs (all puzzles) | 207 | 620 |
| F3 passes | 479 | 1,406 |
| stream time / matcher time (s) | 167 / 221 | 632 / 784 |
| targets priced / improved on the bound | 4,513 / 3,217 (71%) | 9,951 / 6,512 (65%) |
| emitted by star / by Planner (targets) | 1,040 / 388 | 1,109 / 319 |
| instructions from star / Planner plans | 7,777 / 2,169 | 7,935 / 1,668 |

The numba kernels are compiled (or loaded from cache) before the timed runs; a cold process adds the JIT time once. The cache is written to `~/.cache/santa_numba` (the directory `mitm_fast` uses), not into the repository. The second 8 s run: 9,880 (independent 2,349, mixed 3,276, shared 2,670, multiplicative 1,579), 5.24 / 5.21 s, max 6.9 s.

### 4.2 Matched targets per cost level

Verified star plans that beat the current bound (Planner or surviving older plan), all epochs, 8 s run (3,217 plans):

| Cost | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | ≥ 15 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Share | 1.2% | 6.9% | 12.8% | 12.9% | 15.2% | 13.5% | 9.8% | 10.2% | 6.3% | 3.7% | 3.1% | 2.0% | 2.5% |

Cost of the star plans actually emitted (1,040 targets, mean 7.5): 3: 30, 4: 119, 5: 132, 6: 112, 7: 169, 8: 108, 9: 108, 10: 133, 11: 58, 12: 44, ≥ 13: 27. The Planner emitted 388 targets (mean 5.6), 256 of them at cost ≤ 5 where it is as good as the matcher.

**Exact matches versus residual plans.** Kind of the 1,038 star plans emitted in the second 8 s run (`full8d.log`):

| Forward level of the final match | no residual step (the literal idea) | 1 residual step | 2 | 3 |
|---|---:|---:|---:|---:|
| F0 | 1 | 58 | 31 | 1 |
| F1 | 5 | 116 | 40 | 1 |
| F2 | 144 | 343 | 67 | 1 |
| F3 (stream hit) | 124 | 102 | 4 | 0 |
| **All** | **274 (26%)** | **619** | **142** | **3** |

690 of the 1,038 plans (66%) use at least one F3 value found by the stream as nearest neighbour, and 230 end in an exact stream hit. The residual-free plans are the cheap ones (cost 3–6).

The same split, measured by switching the residual move off (`residual=False`, `qcap` raised so that every backward value is probed):

| | Exact only | Full method |
|---|---:|---:|
| targets matched from the four mid-run states below (112 targets) | 2 (costs 5 and 6, both F3 hits) | 110 |
| 13-puzzle slice, 8 s (v2 = 3,013) | 2,898 (−3.8%); 99 targets emitted by the matcher, all at cost 3–6 | 2,469 (−18.1%) |

Unbounded pricing of every remaining target from one fixed mid-run state (`t1.py`, pool = all 45–48 register values, 3 passes):

| Puzzle | Targets | Matched | Star costs | Sum star | Sum Planner (budget 300) | Time |
|---|---:|---:|---|---:|---:|---:|
| practice_0005 (41-bit, independent) | 29 | 29 | 6: 4, 7: 20, 8: 5 | 204 | 410 | 3.1 s |
| practice_0008 (51-bit, independent) | 27 | 27 | 8: 1, 9: 10, 10: 16 | 258 | 627 | 4.0 s |
| practice_0018 (60-bit, independent) | 31 | 29 | 11: 1, 12: 6, 13: 3, 14: 14, 15: 4, 16: 1 | 469 (min with Planner) | 1,030 | 4.6 s |
| practice_0002 (60-bit, mixed) | 25 | 25 | 5: 1, 7: 5, 8: 2, 9: 2, 10: 4, 11: 11 | 235 | 558 | 7.8 s |

These match what §3.2.1 of `exactness_analysis.md` found with a materialised F3 for the 41- and 51-bit puzzles (6–8 and 9–10 per target) and go further on the 60-bit ones, where one residual level found nothing.

### 4.3 Hub statistics

A *hub* is a forward value met by the backward stars of at least two targets in the same epoch. Second 8 s run (`full8d.log`, 247 epochs), counted per epoch and summed:

| Forward values | Distinct values | Met by ≥ 2 targets | Most targets on one value |
|---|---:|---:|---:|
| exact matches in F0 (pool values) | 866 | 246 (28%) | 5 |
| exact matches in F1 | 15,834 | 3,995 (25%) | 14 |
| exact matches in F2 | 203,261 | 31,136 (15%) | 12 |
| exact matches in F3 (stream hits) | 5,081 | 8 (0.2%) | 2 |
| F3 anchors of the residual entries that were kept (12 per target and pass) | 22,449 | 347 (1.5%) | 6 |

The held-out run gives the same picture (F1 24%, F2 15%, F3 hits 0.05%, kept anchors 1.1%).

Reading:
- **F3 values are almost never shared.** A stream hit or a kept F3 anchor serves a second target in 0.2–1.5% of cases. The brief's expectation that forward F3 values matching several targets are natural hubs is not borne out: F3 is so thin near the targets that two targets do not meet the same value.
- **Sharing happens at F1 and F2**, i.e. among the small values at the bottom of residual chains, where the forward sets are dense (§2.1). 15–25% of the matched F1/F2 values are met by two or more targets. Each such hub saves at most 1–2 instructions, and an F0 hub saves nothing.
- The policy does not use the statistic. It keeps one best plan per target, so a value is reused only implicitly: once a plan is emitted, its intermediates sit in scratch registers and the next epoch's pool contains them at cost 0.
- An earlier count of *all* recorded nearest values (not only the kept ones) showed anchors serving up to 32 targets. That was an artefact: the largest stream value is the "nearest below" of every backward value above it.

### 4.4 Variants tried (13-puzzle slice `P[0::16]`, 8 s, v2 = 3,013)

| Variant | Total |
|---|---:|
| default (3 passes, qcap 60,000, 12 roots) | 2,469 |
| first epoch from the starting values (`first_pool=1`) | 2,489 |
| 2 passes | 2,525 |
| qcap 20,000 | 2,475 |
| no S∘S star in round 0, 24 roots | 2,500 |
| default, `time_limit=24` | 2,408 |

All were run before the pin fix of §2.5. Epoch scheduling depends on the wall clock, so runs are not reproducible: two runs of the final code on the 50 puzzles gave 9,930 and 9,880 (0.5%). Differences of 1% in this table are therefore not established; only "3 passes are better than 2" (2.3%) and "more time helps a little" (2.5%) should be read from it. On the full 50, `first_pool=1` with 8 passes for small pools gave 9,966 against 9,930.

The defaults were chosen on this slice, which is a subset of the 50 evaluation puzzles. The held-out check is `P[1::4]` (50 other puzzles, final defaults, one run): **13,368 → 10,463 (−21.7%)**, independent −23.8% (18 puzzles), mixed −23.3% (9), shared −18.9% (10), multiplicative −10.2% (10), 4.4 s/puzzle, 0 invalid.

## 5. Comparison with mitm_oracle

| | mitm_oracle (F3) | star_match |
|---|---|---|
| F3 | built, deduplicated, sorted: 7–30 s, ~1 GB | streamed: ~1 s per pass, nothing stored |
| Cost of one more query | 0.5–1.3 s per target (iterate F2, look up in F3) | none while it fits in the pass (60,000 backward values per pass, all targets together) |
| Cost of one more residual level | a recursive call per candidate | one more pass (~1 s) for all targets |
| Pool | frozen once per puzzle | rebuilt about 3 times in 8 s |
| Splits F_i op F_j | all i, j ≤ 3 including F3 op F3 | one side must be a single backward chain: F_i op S and F_i op F1 for i ≤ 3 in full; F_i op F2 and F_i op F3 only for the *nearest* F2 / F3 value (the residual move); **no general F3 op F2 or F3 op F3** |
| Nearest-value residual | nearest 6 per level, target only | nearest below/above for every probed backward value, i.e. nearest value of F3 ± S, F3 ± F1 to the target |
| Level 3 | exact via `BudgetTable` | exact via star + diamond (checked against brute force) |
| Witness | `BudgetTable.cost` per value | parent pair recorded by the generator |

- The streamed design wins when few passes are needed per pool. The break-even against sorting F3 once is about 3 passes per pool: a numba generate-and-sort of 2·10⁷ values should take 2–3 s (`mitm_fast.py` is that port; not measured here), after which any number of nearest-value queries is free. The two are complementary: a sorted F3 would let this module drop `qcap` and add F3 op F3 by a two-pointer walk.
- The F3 op F3 caveat of the brief is real: §3.2.1 found 10–40 such plans of cost 7 for four of five 41-bit targets. Here the 29 targets of that puzzle are priced at 6–8 (4 at 6, 20 at 7, 5 at 8) through F3 anchor + residual, so I expect the loss from the missing split to be at most about one instruction for the targets priced at 8 and none above 50 bits, where §3.2.1 found no direct split. **[estimate: no same-pool comparison with `MitmOracle` was run]**

## 6. Next steps

1. **Hubs have to be made, they are not found.** Best plans share F3 values in only 0.2–1.5% of cases (§4.3), so tie-breaking towards shared anchors will not pay. The version that could pay keeps the k nearest anchors per backward value and solves a small covering problem: one anchor that is second-best for two targets costs 3 + 2 residual chains instead of two anchors. [not tested]
2. **Incremental epochs.** After emitting a target only a few pool values change; streaming only pairs that involve a new value is about 4k/40 of a pass for k new values. Needs level tags on F1/F2. [not implemented]
3. **Sorted F3 when the time limit allows** (share `mitm_fast`'s build): unlimited backward values per pass and the F3 op F3 two-pointer search for the 41–50-bit band.
4. **The first target.** With 3–5 starting values the matcher finds nothing better than the Planner, which spends 12–36 instructions on it (the 22–36 entries in the Planner histogram). A dedicated opening is still missing.
5. **Multiplicative puzzles gain least (−10%)**: the Planner already emits most of their targets at cost ≤ 5; the matcher's residual move is additive only. A multiplicative residual (nearest forward value to t / x) is the analogous move.
6. **Scored set.** Not run here. The policy uses no family information; time per puzzle is bounded by `time_limit` plus the v1 tail.
