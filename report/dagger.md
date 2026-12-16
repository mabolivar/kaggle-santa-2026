# DAgger (cost-sensitive, AggreVaTe-style) for the learned_v2 candidate ranker

**Status (2026-12-16 05:00 UTC):** rounds 1 and 2 validated (−1.9% and −1.8% on validation); round-2 data collection with π3 is running.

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
| decisions on emitted trees (all puzzles) | about 6,000 |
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
| r1A | A | 0.25 | 0 | 0 | crashed on puzzle 2 (see note) | | |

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

- On the effect size: the noise floor from witness order is about ±0.5%. A gain of −1.5% to −1.9% with 27–32 wins against 14–16 losses is beyond that, though n = 50 puzzles.

## 5. Final test (30 scored puzzles)

(pending)

## 6. Next step

Finish the round-0 collection, train π2, and validate α ∈ {0.25, 0.5, 1}.
