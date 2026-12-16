# DAgger (cost-sensitive, AggreVaTe-style) for the learned_v2 candidate ranker

**Update (2026-12-16, rounds 4–6, §7–8):** π7 replaces π4. On the held-out test it is −4.3% raw and −3.2% +LNS against π4. It is registered as `detlns_dagger2_vr128`. DAgger is paused until it can resume with the split_beam expert.

**Status (2026-12-16 06:20 UTC): done.**
- Three DAgger rounds; selected π4 (look-ahead labels only).
- Validation: −3.6%.
- Scored test, 30 held-out puzzles: raw −4.5% and +30 s LNS −3.7% against `learned_v2_vr128`; +LNS −5.9% against v12 (W/L 27/2).

Code: `src/santa/dagger.py` (new). Weights: `src/santa/dagger_weights.json`.
Scripts, logs and data: `/tmp/claude-0/s/919499637705/scratchpad/dagger/`
(`collect.py`, `train.py`, `val.py`, `expert.py`, `*.log`, `r*.pkl`).
No existing file was changed except for the `policies.py` registration at the end.

## 1. Design as implemented

**Learner π.** π is the first-step candidate ranking inside `Planner._search`, in `PolicyPlanner`, a subclass of `FastPlanner`.
- **Score.** score = base + α·w·φ.
  - base is `learned_v2`'s own score: c0 plus the sum of ĥ over the children, with `DEFAULT_W`.
  - φ has 19 scale-free features. They are the DARP set: the kind one-hot, radix ratio, radix × rel(n), the children counted by class (in S, in P, other), other × rel(n), and the summed rel, near and div of the "other" children.
  - Two new sharing features are added:
    - `share` = Σ over new children c of log2(1 + #(t, s)), with t a remaining target other than n, s ∈ S, and t one step from c (t = c ± s, s − c, c·s). It uses a per-round numpy index.
    - `nT` = the number of children that are themselves remaining targets.
- **Where it acts.** Only the top M = 10 candidates by base score are re-ranked. With w = 0 the planner reproduces `learned_v2` and `learned_v2_vr128` **exactly**: 10 of 10 practice puzzles were identical, program for program.
- **What π decides.** The ranker acts through:
  - beam membership (the top 3 are searched);
  - tie-breaks among equal realised cost;
  - the single choice once the budget is exhausted.
- **Variant μ > 0.** This also adds μ·w·φ to the realised cost when choosing among the explored candidates.

**Expert labels**
- **(A) Hindsight.** `value_lns.improve` runs for 5 s with two seeds on the squeezed 48-register program. The decisions on the emitted trees are mapped by value.
  - A decision at n, with n still in the improved program, is *corrected* in either of two cases:
    - its chosen candidate created a helper that LNS removed (weight 1);
    - n's recipe changed (weight 0.5).
  - The better action is the candidate with the highest consistency score: +2 if its top operation equals the P* recipe, then +1 for each new value the improved program uses and −1 for each removed one.
  - A label is kept only if both LNS seeds produce it and LNS shortened the program.
- **(B) Look-ahead.** For a sampled decision (S, n), each of π's top 6 candidates is evaluated, plus the candidates (A) prefers or chose. For each candidate a:
  1. Force a at n, and plan its children with π.
  2. Substitute the result into that round's tree and emit it.
  3. Roll out H = 4 more cheapest-next rounds with π.
  4. Add a cost-to-go: Σ over remaining targets of (c0 + κ·log2(1 + distance to the nearest register value)), with κ and c0 fitted per puzzle on the run's own rounds.
  - L(a) is the instructions emitted plus the cost-to-go.
- **Training.** A pairwise logistic loss on φ differences, with the base-score difference as a fixed offset. B pairs are weighted by min(regret gap, 3) divided by the number of candidates; A pairs are weighted by wA·w. A ridge penalty λ‖w‖² is added. α is then line-searched on validation program length.

## 2. Expert check (before collecting labels)

Rollout-argmin at the root decision of every round, against π (`learned_v2`), 128 virtual registers, H = 4, top 6 (`expert.py`, `expert_H4.log`):

| puzzle | family | π (learned_v2_vr128) | rollout expert | root decisions changed |
|---|---|---:|---:|---:|
| practice_0002 | mixed | 284 | 277 | 9 |
| practice_0006 | shared | 30 | 28 | 4 |
| practice_0010 | multiplicative | 136 | 131 | 12 |
| practice_0014 | multiplicative | 131 | 129 | 13 |
| practice_0018 | independent | 404 | 386 | 16 |
| practice_0022 | multiplicative | 132 | 134 | 19 |
| **total** | | **1,117** | **1,085 (−2.9%)** | wins/losses 5/1 |

**The look-ahead expert is stronger than the student, so its labels carry signal.** It costs about 1–4 minutes per puzzle, so it can be used only at training time.

## 3. Round 0 labels

π1 = `learned_v2`, 128 virtual registers, 30 training puzzles (practice, index % 4 ≠ 0, not tiny). 996 s on 1 core (`r0.log`, `r0.pkl`).

| quantity | value |
|---|---:|
| decisions on emitted trees (all puzzles) | not counted; estimated at 5–7k from about 75–330 per puzzle in the reproduction run |
| (A) hindsight-corrected decisions, agreed by both LNS seeds | **272** (1,443 pairs) |
| (B) look-ahead decisions (≤ 3 A-flagged + 2 random per puzzle), top 6 + A's candidates | **148** (147 with non-zero spread) |
| construction → 5 s LNS (best of 2 seeds) | 6,752 → 6,431 (−4.8%) |
| A-flagged decisions whose P* recipe matches a candidate exactly | low (1 puzzle smoke test: 4 of 56 changed recipes) |

**How A and B agree (88 decisions that carry both labels): 35 agree (40%), 40 disagree (45%), 13 tie.**
- Hindsight corrections from a short LNS do not predict rollout costs.
- This fits the advisor's warning: LNS walks plateaus, so most recipe changes are neutral drift, and LNS rebuilds the value set globally rather than correcting one decision.
- **Only B was shown to be a stronger expert (§2).** A is therefore treated as a candidate label source and selected on validation, not trusted by default.

## 4. DAgger rounds: validation (practice[::4], 50 puzzles, raw `*_vr128` construction length)

Baseline π1 = `learned_v2_vr128`: **9,269** (200 s on 1 core). Wins and losses are counted per puzzle against the baseline. Every program passed `check_program`.

**Round 1: π2 trained on the round-0 data D0, with λ = 0.3**

| variant | labels | α | μ | gate | total | Δ | W/L |
|---|---|---:|---:|---:|---:|---:|---:|
| r1B | B | 1.0 | 0 | 0 | 9,272 | +0.03% | 20/28 |
| r1B | B | **0.5** | 0 | 0 | 9,132 | **−1.48%** | 27/16 |
| r1B | B | 0.25 | 0 | 0 | 9,163 | −1.14% | 30/16 |
| r1B | B | 1.0 | 1.0 | 0 | 9,413 | +1.55% | 14/32 |
| r1B | B | 0.5 | 0.5 | 4 | **9,092** | **−1.91%** | 32/14 |
| r1AB | A + B | 0.5 | 0 | 0 | 9,473 | +2.20% | 17/31 |
| r1A | A | 0.25 | 0 | 0 | crashed on puzzle 2 (see note); not re-run after the fix | | |

**Note on the crash.** A-only weights produced a self-nested plan, V = (a·q − 1) + 1 with a·q = V, on which the pre-existing `Machine.emit_tree` raises `KeyError`.
- Fix: `dagger.canon` rewrites every tree so that each value has one subtree, and drops the redundant outer operation.
- `solve_vr` also falls back to `learned_v2` if the policy fails.
- The w = 0 reproduction still holds.

**Reading**
- Hindsight (A) labels make the policy worse, consistent with the 40% agreement in §3. Look-ahead (B) labels help.
- The scale of the residual matters: α = 1 is neutral, α = 0.5 is best.
- Letting the learned term act on the in-beam selection at long-horizon nodes adds another −0.4%. The expert check gained by changing selection, so this is expected.
- π2, used for the round-1 data collection, is r1B at α = 0.5, μ = 0, chosen before the μ result was in.
**Round 2: π3 trained on D0 ∪ D1 (B only, λ = 0.3)**

D1 was collected with π2 on 30 other training puzzles: A 224, B 208 decisions (206 with spread). A and B again disagree: 39 agree, 42 disagree, 11 tie.

| variant | α | μ | gate | total | Δ | W/L |
|---|---:|---:|---:|---:|---:|---:|
| r2B (29 of the 30 D1 puzzles) | 0.5 | 0 | 0 | 9,099 | **−1.83%** | 30/15 |
| r2B (29 of the 30 D1 puzzles) | 0.5 | 0.5 | 4 | 9,116 | −1.65% | 31/13 |

π3 (`pi3` in the weights file) is the same fit on all 30 D1 puzzles. The weights barely moved: for example, `share` went from 0.956 to 0.962.

**Round 3: π4 trained on D0 ∪ D1 ∪ D2 (B only, λ = 0.3)**

D2 was collected with π3. The collector was killed by the shared OOM killer after 20 of 30 puzzles; the per-puzzle pickles survived. D2 has A 151 and B 140 decisions, and A and B agree 29, disagree 29, tie 6. Aggregate D: 496 B decisions, 9,252 training pairs.

| variant | α | total | Δ | W/L |
|---|---:|---:|---:|---:|
| π3 (D0 + all of D1), for reference | 0.5 | 9,080 | −2.04% | 29/15 |
| π4 | 0.5 | 9,048 | −2.38% | 32/14 |
| π4 | 0.75 | 9,014 | −2.75% | 34/11 |
| **π4** | **1.0** | **8,937** | **−3.58%** | **36/11** |
| π4 | 1.5 | 9,032 | −2.56% | 27/18 |

**Summary by DAgger round (best validated α)**

| policy | data | validation total | Δ vs learned_v2_vr128 |
|---|---|---:|---:|
| π1 = learned_v2_vr128 | none | 9,269 | |
| π2 | D0 (148 B) | 9,092 (μ 0.5, gate 4) / 9,132 (plain) | −1.9% / −1.5% |
| π3 | D0 + D1 (356 B) | 9,080 | −2.0% |
| **π4 (selected)** | D0 + D1 + D2 (496 B) | **8,937** | **−3.6%** |

At fixed α = 0.5: π2 −1.48%, π3 −2.04%, π4 −2.38%. The α grids differ between rounds; π3 was run at 0.5 only.

**Selected policy: π4 at α = 1.** It is stored as `pi4`, the `"selected"` entry in `dagger_weights.json`, and registered as `learned_dagger_vr128` and `detlns_dagger_vr128` (+ 30 s LNS). Its CPU time is about the same as `learned_v2_vr128`: 173–250 s per 50-puzzle validation pass, against 200 s.

**π4 weights (residual on top of base; lower score = better):**
- `mrel` +2.0 and `srel` −1.3: prefer splitting a residual into balanced parts rather than leaving one big "other" child.
- `nO` −0.68: the base over-penalises unresolved children, consistent with the long-horizon value of new helpers.
- `rad` −0.5 and `rad_reln` +0.6: prefer large radices at small nodes.
- `k_mulr` −0.27 and `k_mulsub` −0.43: prefer Horner steps.
- `k_dbl` +0.46.
- `share` **+1.05**: candidates whose new children are one step from many other targets are ranked *lower*. This is counter-intuitive. A likely confound is that such children are small or common values whose sharing the base already credits. Not investigated.
- `nT` never fired: children are almost never remaining targets.

- On the effect size: the noise floor from witness order is about ±0.5%. A gain of −1.5% to −1.9% with 27–32 wins against 14–16 losses is beyond that, though n = 50 puzzles.

## 5. Final test (30 scored puzzles)

**Setup**
- Puzzles `puzzles.csv[17::33][:30]`, which were never used for training or selection.
- "base" is `learned_v2_vr128`; "new" is `learned_dagger_vr128` (π4).
- "+LNS" means construction plus `value_lns.improve` for the rest of 30 s wall clock, seed 0, which is `det_lns`.
- The two policies were interleaved per puzzle. The test ran as one process of mine next to the 3-worker full run: part 1 started after part 0 finished.
- The base raw lengths equal the stored `learned_v2_vr128` lengths in `submissions/vr128_policies.csv` on 30 of 30 puzzles, so the comparison is against the real baseline. The registered `learned_dagger_vr128` and `detlns_dagger_vr128` were also run once through `POLICIES` (scored_0216: 184 and 169, both verified).
- v12 lengths come from `submissions/v12.csv`. Every program passed `check_program`. Logs: `test_p0.log` and `test_p1.log`.

| | v12 | base raw | **new raw** | base + LNS | **new + LNS** |
|---|---:|---:|---:|---:|---:|
| total (30) | 6,042 | 6,235 | **5,955** | 5,901 | **5,685** |
| Δ vs base (same column type) | | | **−4.5%** | | **−3.7%** |
| Δ vs v12 | | +3.2% | −1.4% | −2.3% | **−5.9%** |
| W/L vs base | | | 22/5 | | 22/4 |
| W/L vs v12 | | | | 23/4 | **27/2** |

| puzzle | v12 | base raw | new raw | base + LNS | new + LNS |
|---|---:|---:|---:|---:|---:|
| scored_0018 | 155 | 155 | 153 | 142 | 147 |
| scored_0051 | 393 | 393 | 405 | 381 | 387 |
| scored_0084 | 45 | 47 | 51 | 40 | 39 |
| scored_0117 | 245 | 246 | 231 | 236 | 228 |
| scored_0150 | 210 | 210 | 200 | 202 | 197 |
| scored_0183 | 403 | 427 | 384 | 403 | 365 |
| scored_0216 | 201 | 205 | 184 | 195 | 168 |
| scored_0249 | 362 | 391 | 336 | 377 | 332 |
| scored_0282 | 46 | 51 | 52 | 44 | 43 |
| scored_0315 | 292 | 292 | 304 | 279 | 293 |
| scored_0348 | 3 | 3 | 3 | 3 | 3 |
| scored_0381 | 255 | 255 | 244 | 244 | 241 |
| scored_0414 | 152 | 159 | 157 | 143 | 143 |
| scored_0447 | 293 | 293 | 285 | 275 | 278 |
| scored_0480 | 172 | 176 | 171 | 170 | 165 |
| scored_0513 | 180 | 190 | 182 | 182 | 177 |
| scored_0546 | 177 | 177 | 173 | 170 | 166 |
| scored_0579 | 207 | 207 | 194 | 196 | 187 |
| scored_0612 | 365 | 365 | 361 | 354 | 349 |
| scored_0645 | 242 | 242 | 240 | 235 | 232 |
| scored_0678 | 203 | 206 | 198 | 191 | 189 |
| scored_0711 | 23 | 27 | 27 | 22 | 21 |
| scored_0744 | 418 | 420 | 383 | 396 | 371 |
| scored_0777 | 43 | 46 | 46 | 35 | 35 |
| scored_0810 | 35 | 39 | 37 | 29 | 29 |
| scored_0843 | 171 | 171 | 167 | 162 | 159 |
| scored_0876 | 251 | 264 | 243 | 251 | 237 |
| scored_0909 | 181 | 222 | 205 | 212 | 195 |
| scored_0942 | 175 | 207 | 188 | 195 | 173 |
| scored_0975 | 144 | 149 | 151 | 137 | 136 |

**Reading**
- The validation gain (−3.6%) transfers to the scored distribution, at −4.5% raw.
- About 80% of it survives LNS (−3.7%). LNS does not substitute for better long-horizon construction decisions.
- The biggest gains are on large puzzles (scored_0183, 0216, 0249, 0744, 0909, 0942: −7 to −12%). The scored file has no family column.
- Losses are on a few puzzles (scored_0051, 0315: +3–5%).

## 6. Recommendation and next steps

1. **(Superseded by §8: use `detlns_dagger2_vr128`, which runs π7.) Use `detlns_dagger_vr128` in place of `detlns_learned_vr128`** in the full run, and add it to the portfolio. It has the same CPU budget and gives −3.7% on the held-out scored test.
2. **Hindsight (A) labels were not shown to help as implemented.**
   - Across 3 rounds, A and B agree at chance: 103 agree, 111 disagree, 30 tie, out of 244 overlapping decisions.
   - The one A+B fit (wA = 1, α = 0.5, round 1) made validation 2.2% worse.
   - A-only was never validated, because the run crashed before the fix.
   - **π4 therefore uses look-ahead (B) labels only.**
3. **More DAgger rounds probably pay, but this is not established.**
   - At fixed α = 0.5, validation went −1.48 → −2.04 → −2.38% for π2, π3 and π4. Each step is about the size of the ±0.5% noise.
   - The jump to −3.6% came from α = 1 on π4. π3 was only run at α = 0.5.
   - The cheapest next gain is more B labels, which can run 2 processes once the CPU is free: about 45 s per puzzle and 7 decisions per puzzle. Re-select α each round.
   - Also worth trying: more root decisions in the B sample, which the expert check showed matter, and H = 6.
4. **Investigate the positive `share` weight.** It may be a confound with the base ĥ. A per-child "makes another target cheaper" feature measured with ĥ, not the one-step table, may work better.

**Caveats**
- **Message correction.** The round-2 message to main said "D0+D1 = 557 B decisions"; the correct figure is 356 (148 + 208). Final aggregate: A 647, B 496.
- π4's validation was reported in the final message rather than in a separate round-3 message.
- Validation is 50 puzzles and the test is 30. α was selected on validation (5 values), so the validation number is slightly optimistic; the test was run once.
- LNS wall clock under shared load adds noise to the +LNS column. The policies were interleaved to limit it.

## 7. DAgger rounds 4+ (2026-12-16)

**Changes from rounds 1–3**
- **Collection is B only** (`collect2.py` in the scratchpad). The two LNS runs and the hindsight labels are skipped.
- **State mix.** Each puzzle gets 12 states: 6 root decisions (n = the round's target) and 6 uniform non-root decisions on the emitted trees. Before, about 3 of 7 states were hindsight-flagged, so the state distribution differs from D0–D2.
- **Candidates.** Each state labels the policy's top 6 plus 2 random candidates from policy ranks 6–9, so the ranker can learn to promote candidates from outside its own top 6.
- **Unchanged:** the expert (H = 4, bit-count cost-to-go), λ = 0.3, and the features.
- **α grid.** Each round uses the fixed grid 0.5, 0.75, 1, 1.5, extended when the best value is at the edge.
- **Puzzles.** Round 4 used the 44 training puzzles not yet used: `TR[3::4]` (34) and `TR[2::4][20:30]` (10, dropped by the OOM kill in round 3). Later rounds revisit training puzzles under the new policy.
- **Workers.** 2 processes, with `OMP/NUMBA_NUM_THREADS=1`.
- **Reproduction check.** π4 at α = 1 reproduced the validation total of 8,937 exactly in this container (`val_pi4chk`).

**Offline learning curve.** This is the puzzle-split holdout in `lc.py`: first-choice regret in label units, lower is better.

| data | train states | regret |
|---|---:|---:|
| holdout over D0–D2 (base regret 3.08) | | |
| D0 | 123 | 2.97 |
| D0–D1 | 290 | 2.93 |
| D0–D2 | 367 | 2.78 |
| holdout over D0–D3 (base regret 2.33) | | |
| D0–D2 | 381 | 2.60 |
| D0–D3 | 762 | 2.43 |

- The curve still improves with more data, but the offline metric is weak. On D3, the states π4 itself visits, π4's ranking has a *higher* first-choice regret than the base: 2.02 against 1.82, with top-3 hit rates of 0.63 and 0.64.
- So the offline ranking metric does not predict the validation gains. Selection is by validation program length only.

**Round 4: π5 trained on D0–D3 (B only)**

D3 was collected with π4 (α = 1) on 44 puzzles. It has **524 B states** (263 of them root states, 515 with non-zero spread) and took 30 min on 2 processes. Aggregate B is 1,020 states and 24,300 pairs.

| π5 α | validation total | Δ vs learned_v2_vr128 | W/L vs learned_v2_vr128 | Δ vs π4 (8,937) | W/L vs π4 |
|---:|---:|---:|---:|---:|---:|
| 0.5 | 9,079 | −2.05% | 34/13 | +1.59% | 11/33 |
| 0.75 | 8,991 | −3.00% | 36/10 | +0.60% | 20/22 |
| 1.0 | 8,858 | −4.43% | 39/5 | −0.88% | 28/14 |
| **1.25** | **8,804** | **−5.02%** | **39/7** | **−1.49%** | **33/12** |
| 1.5 | 8,803 | −5.03% | 37/9 | −1.50% | 33/11 |
| 2.0 | 8,875 | −4.25% | 31/13 | −0.69% | 21/23 |

- **Selected: π5 at α = 1.25.** It sits on the 1.25–1.5 plateau and has the better W/L. It is stored as `pi5`; `"selected"` stays `pi4`.
- **Weights.** Most weights are close to π4's: `mrel` +2.2, `srel` −1.1, `nO` −0.68.
- **Exception.** `share` changed sign, from +1.05 to −0.17. That supports the confound reading in §6.4.

**Round 5: π6 trained on D0–D4 (B only)**

D4 was collected with π5 (α = 1.25) on the 34 puzzles `TR[0::4]`. These are the D0 puzzles, revisited under the new policy. D4 has **408 B states** and took 35 min on 2 processes. Aggregate B is 1,428 states and 33,485 pairs.

Offline check on D4, the first-choice regret on states visited by π5:

| ranker | regret |
|---|---:|
| base | 2.51 |
| π4 | 2.26 |
| π5 | 2.25 |
| fit on D0–D4, in-sample | 2.19 |

| π6 α | validation total | Δ vs learned_v2_vr128 | W/L vs learned_v2_vr128 | Δ vs π4 | W/L vs π4 | Δ vs π5 (8,804) | W/L vs π5 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.5 | 8,974 | −3.18% | 31/13 | +0.41% | 19/24 | | |
| 0.75 | 8,894 | −4.05% | 37/10 | −0.48% | 26/19 | | |
| 1.0 | 8,822 | −4.82% | 41/5 | −1.29% | 31/11 | +0.20% | 23/20 |
| 1.25 | 8,768 | −5.41% | 41/6 | −1.89% | 33/11 | −0.41% | 24/22 |
| **1.5** | **8,735** | **−5.76%** | **37/8** | **−2.26%** | **31/13** | **−0.78%** | **24/19** |
| 2.0 | 8,723 | −5.89% | 37/10 | −2.39% | 31/14 | | |
| 2.5 | 8,833 | −4.70% | 34/12 | −1.16% | 23/23 | | |
| 3.0 | 8,892 | −4.07% | 33/14 | −0.50% | 19/27 | | |

**Selected: π6 at α = 1.5**, the interior of the 1.5–2.0 plateau. It is stored as `pi6`.
- **Noise.** The step from π5 to π6 (−0.8%, W/L 24/19) is near the ±0.5% noise floor. The step from π4 to π6 (−2.3%, W/L 31/13) is not.
- **Optimism.** α was picked from 8 values on the same 50 puzzles, so the validation number is somewhat optimistic.
- **Weights.** `share` moved further negative, to −0.63. `snear` and `sdiv` became positive, at +0.2.

**Round 6: π7 trained on D0–D5 (B only)**

D5 was collected with π6 (α = 1.5) on the 34 puzzles `TR[1::4]`, the D1 puzzles revisited. D5 has **406 B states** and took 33 min. Aggregate B is 1,834 states and 42,574 pairs.

Offline check on D5, the first-choice regret on states visited by π6:

| ranker | regret |
|---|---:|
| base | 1.72 |
| π4 | 1.85 |
| π5 | 1.75 |
| π6 | 1.67 |

The weights are converging: `mrel` 2.06, `srel` −0.79, `nO` −0.71, `share` −0.53, `snear` +0.37.

| π7 α | validation total | Δ vs learned_v2_vr128 | W/L vs learned_v2_vr128 | Δ vs π4 | W/L vs π4 | Δ vs π6 (8,735) | W/L vs π6 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.75 | 8,892 | −4.07% | 38/9 | −0.50% | 27/14 | | |
| 1.0 | 8,817 | −4.88% | 41/5 | −1.34% | 32/12 | | |
| 1.25 | 8,713 | −6.00% | 41/5 | −2.51% | 35/9 | −0.25% | 20/18 |
| **1.5** | **8,701** | **−6.13%** | **40/5** | **−2.64%** | **33/11** | **−0.39%** | **21/17** |
| 2.0 | 8,788 | −5.19% | 36/10 | −1.67% | 23/21 | +0.61% | 17/26 |
| 2.5 | 8,763 | −5.46% | 37/11 | −1.95% | 25/16 | | |

**Selected: π7 at α = 1.5**, stored as `pi7`.
- **Diminishing returns.** The best validation totals by round are π4 8,937, π5 8,804, π6 8,735 and π7 8,701. The last two steps are each within the ±0.5% noise floor.
- **Candidate for the held-out test.** π7 is the only one tested.
- **Decision rule, fixed before the test.**
  - π7 beats π4 if the held-out +LNS total, averaged over seeds 0 and 1, is lower by more than both of these:
    - the seed-to-seed spread of π4's own +LNS total;
    - 0.5%.
  - π7 must also have more wins than losses per puzzle.

## 8. Held-out test, rounds 4+: π7 against π4 (30 scored puzzles)

**Setup**
- **Puzzles.** The same 30 held-out puzzles as §5: `puzzles.csv[17::33][:30]`.
- **Script.** `test2.py`, run as 2 processes.
- **Order.** π4 and π7 are interleaved per puzzle, and the order alternates with the puzzle and the seed.
- **+LNS.** Each +LNS run is a fresh construction plus `value_lns.improve` for the rest of 30 s wall clock, done once with seed 0 and once with seed 1.
- **Reproduction check.** π4 raw reproduces §5 exactly: 5,955, the same on 30 of 30 puzzles. π4 +LNS with seed 0 is 5,689, against 5,685 in §5.
- **Verification.** Every program passed `check_program`.

| | π4 | **π7** | Δ | W/L (π7 vs π4) |
|---|---:|---:|---:|---:|
| raw construction | 5,955 | **5,698** | **−4.32%** | 23/6 |
| +LNS, seed 0 | 5,689 | 5,512 | −3.11% | 21/6 |
| +LNS, seed 1 | 5,692 | 5,501 | −3.36% | 20/5 |
| **+LNS, mean of 2 seeds** | 5,690.5 | **5,506.5** | **−3.23%** | 19/5 (seed-summed) |
| seed-to-seed spread of +LNS | +0.05% | −0.20% | | |

**Further totals**
- Taking the per-puzzle min of π4 and π7 at +LNS seed 0 gives 5,493. This is the `solve.py` portfolio of both policies.
- The best of all four +LNS runs gives 5,463.

**Reading**
- **Decision rule met.** The gain is −3.2%, more than the 0.05% π4 seed spread and more than 0.5%, with 19 wins against 5 losses.
- **π7 beats π4 on held-out data.** The validation gain (−2.6%) transferred: −4.3% raw, and about 75% of it survives LNS.
- **Against learned_v2_vr128.** Using the §5 base, which ran under a different load, π7 is about −8.6% raw and −6.7% +LNS.
- **Largest gains.**
  - scored_0051 and scored_0315 were π4's two worst losses in §5. On them π7 is −15% and −12% raw.
  - scored_0183, 0447 and 0612 gain −6 to −8%.
- **Losses.** The biggest is scored_0216, at +6% after LNS.

| puzzle | π4 raw | π7 raw | π4 +LNS s0 | π7 +LNS s0 | π4 +LNS s1 | π7 +LNS s1 |
|---|---:|---:|---:|---:|---:|---:|
| scored_0018 | 153 | 152 | 146 | 143 | 143 | 138 |
| scored_0051 | 405 | 346 | 390 | 342 | 396 | 344 |
| scored_0084 | 51 | 49 | 39 | 38 | 39 | 39 |
| scored_0117 | 231 | 226 | 225 | 222 | 225 | 223 |
| scored_0150 | 200 | 188 | 191 | 186 | 195 | 184 |
| scored_0183 | 384 | 353 | 366 | 346 | 367 | 345 |
| scored_0216 | 184 | 186 | 169 | 179 | 166 | 178 |
| scored_0249 | 336 | 332 | 328 | 326 | 328 | 323 |
| scored_0282 | 52 | 51 | 43 | 45 | 44 | 43 |
| scored_0315 | 304 | 269 | 296 | 265 | 297 | 265 |
| scored_0348 | 3 | 3 | 3 | 3 | 3 | 3 |
| scored_0381 | 244 | 242 | 241 | 239 | 241 | 239 |
| scored_0414 | 157 | 158 | 146 | 144 | 138 | 142 |
| scored_0447 | 285 | 262 | 276 | 260 | 279 | 260 |
| scored_0480 | 171 | 170 | 166 | 167 | 166 | 165 |
| scored_0513 | 182 | 178 | 178 | 175 | 178 | 173 |
| scored_0546 | 173 | 168 | 164 | 160 | 165 | 160 |
| scored_0579 | 194 | 192 | 186 | 189 | 189 | 190 |
| scored_0612 | 361 | 338 | 353 | 330 | 352 | 332 |
| scored_0645 | 240 | 233 | 233 | 228 | 234 | 227 |
| scored_0678 | 198 | 190 | 191 | 188 | 189 | 188 |
| scored_0711 | 27 | 28 | 21 | 20 | 21 | 21 |
| scored_0744 | 383 | 367 | 370 | 361 | 372 | 360 |
| scored_0777 | 46 | 47 | 34 | 34 | 35 | 35 |
| scored_0810 | 37 | 41 | 29 | 29 | 29 | 29 |
| scored_0843 | 167 | 168 | 161 | 162 | 162 | 164 |
| scored_0876 | 243 | 240 | 235 | 237 | 239 | 237 |
| scored_0909 | 205 | 191 | 191 | 183 | 192 | 183 |
| scored_0942 | 188 | 183 | 180 | 175 | 175 | 180 |
| scored_0975 | 151 | 147 | 138 | 136 | 133 | 131 |

**Registration**
- π7 is stored as `pi7` in `dagger_weights.json`.
- `"selected"` stays `pi4`, so `learned_dagger_vr128` and `detlns_dagger_vr128` are unchanged.
- New policies are `learned_dagger2_vr128` and `detlns_dagger2_vr128`; the latter adds 30 s LNS. Both have the same CPU cost as the π4 versions.
- `learned_dagger_vr128` and `detlns_dagger_vr128` take an optional weights-entry `name`.
- Smoke test on scored_0216 through `POLICIES`: 184 for π4 and 186 for π7 raw, matching the test, and 176 for `detlns_dagger2_vr128`. All were verified.

**Summary by round (best validated α, validation on practice[::4], 50 puzzles)**

| policy | B states | validation | Δ vs π4 (W/L) | held-out raw vs π4 | held-out +LNS vs π4 |
|---|---:|---:|---:|---:|---:|
| π4 (α 1.0) | 496 | 8,937 | | 5,955 | 5,690.5 |
| π5 (α 1.25) | 1,020 | 8,804 | −1.49% (33/12) | not tested | not tested |
| π6 (α 1.5) | 1,428 | 8,735 | −2.26% (31/13) | not tested | not tested |
| **π7 (α 1.5)** | 1,834 | **8,701** | **−2.64% (33/11)** | **5,698: −4.3% (23/6)** | **5,506.5: −3.2% (19/5)** |

**Next steps**
- **Full run.** Run `detlns_dagger2_vr128` on all 1,000 puzzles.
- **More rounds.** Further rounds are unlikely to pay. The π6 → π7 validation step was −0.4%, inside the noise, and the weights have converged.
- **Next lever.** Look at the expert (H = 6, or a better cost-to-go) or at the features, not at more labels.

**Status: paused (2026-12-16).**
- **π5 and π6 are superseded by π7.** Neither was run on the held-out set: a π5 test was started and then stopped on request. Both stay selectable as `pi5` and `pi6` in `dagger_weights.json`.
- **DAgger resumes with the split_beam expert.** Its plan cost replaces the bit-count cost-to-go, once that builder works.
- **Scripts for resuming:** `collect2.py`, `train.py`, `val.py`, `test2.py` and `lc.py`, in the scratchpad `dagger/` directory.
- **Data:** `r0.pkl` to `r5.pkl` are D0 to D5. D0–D2 also hold hindsight (A) labels, which are unused.
