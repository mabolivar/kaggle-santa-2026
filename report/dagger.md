# DAgger (cost-sensitive, AggreVaTe-style) for the learned_v2 candidate ranker

**Status (2026-12-16 03:40 UTC):** round 0 in progress: baseline validation, then label collection.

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

(pending)

## 5. Final test (30 scored puzzles)

(pending)

## 6. Next step

Finish the round-0 collection, train π2, and validate α ∈ {0.25, 0.5, 1}.
