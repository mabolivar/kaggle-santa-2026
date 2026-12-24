---
title: "Santa 2026 | Learning from cooled programs - Plan"
date: 2026-12-24
type: feat
topic: learn-from-cooling
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Santa 2026 | Learning from cooled programs - Plan

## Goal Capsule

- **Objective.** A builder that gets better each round, measured by program length **after** cooling.
- **Means.** Learn from pairs of a build and its cooled program, with a small network that sees the values themselves (KTD1-KTD4).
- **Authority.** The user's chat messages ("compile them and proceed for planning and implementation", 24 Dec), then this plan, then `docs/plans/frontier/LITERATURE.md`.
- **Stop.** A gate fails: record it and stop that line. Production (`scripts/dag_prod.sh`) then gets the machine back.

## Product Contract

- R1. Only our own programs are used for training. Public programs are for comparison only.
- R2. Sealed ids, the frontier holdout and practice_0023 never enter training, tuning or testing, although the production run does build and cool them.
- R3. The 48 test puzzles were used once for the last builder. They stay out of training and selection here, and are a **second-use** test if one is needed; say so in the results.
- R4. Splits are by puzzle. Every comparison is within the same puzzle, at equal CPU, with fresh cooling seeds for scoring (never the runs used for choosing).
- R5. Every reported program passes `santa.verify.check_program`. No solver-default changes, no program files in git, no paid resources.

## Key Technical Decisions

- KTD1. **Measure the ceiling first.** Same start, several cooling seeds: the covariance between seeds is the part of the cooled length that belongs to the start. Everything else is luck that no model can learn.
- KTD2. **Two possible targets.** (a) Whole start: predict the cooled length, choose which builds get cooled (STAGE). (b) Single values: predict which built values survive cooling, and make the builder prefer those (Expert Iteration / SIL). (b) has 100-300 labels per run instead of one.
- KTD3. **Small graph network** in jax on the CPU: one node per value, edges to the operands and users, inputs from the numbers themselves (size, small factors, distance to targets, use counts). It is compared with a tree model on the same per-value numbers without the graph, and with the current score.
- KTD4. **Start from the best builder.** The network's output is an added term that begins at zero, so round 0 equals today's builder.

## Implementation Units

### U1. Ceiling
- 24 training puzzles (12 at 130-189, 12 at 190+), 5 builds each, 2 cooling seeds each, 40 s: 240 runs, 40 minutes.
- **Gate a:** choosing the best of 5 builds with perfect knowledge of the start effect would save at least 1 write per puzzle.
- **Gate b:** whether a value survives agrees between the two cooling seeds clearly more than chance, within a puzzle.

### U2. Can it be predicted on unseen puzzles?
- `scripts/cool_data.py` (labels), `scripts/cool_net.py` (network, tree model, baselines). Five folds by puzzle.
- **Gate:** on unseen puzzles the network beats the tree model or the current score by more than two standard errors. If only the tree model works, use that.

### U3. Does steering the builder help after cooling?
- Add the learned term to `cpp/dagb.cpp`; validation puzzles, equal CPU, fresh seeds, against the current builder.
- **Gate:** fewer writes after cooling. A shorter raw build does not count.

### U4. Rounds
- Build, cool, relearn, only if U3 passes. Stop after three rounds without improvement on validation; then one test and production.

## Verification Contract
- `python -m pytest -q` for the touched Python; replay with `check_program`. No review agents ("Keep things simple; no reviewer agents").

## Definition of Done
- Each gate's result with sample sizes in `docs/plans/frontier/RESULTS.md`, whichever way it goes; code pushed; production resumed.

## Subtasks of long programs (owner's idea, 24 Dec)

Any slice of a program is a puzzle of its own: starts = everything made before the slice, targets = the values of the slice that are targets or are used later. The solver can redo a short
slice much better than a whole long program, so slices could (1) shorten long programs directly and (2) give better training examples for long puzzles, at any distance from the targets.

- **Gate S1, solver.** `scripts/win_cool.py`, 19 long programs from our best, 120 s of CPU per puzzle in each arm: whole program, half slices (4 x 30 s), quarter slices (8 x 15 s).
  Pass: slices end shorter than the whole program by more than two standard errors. Then slices go into production.
  **Result: not passed** (half slices 1.42 +- 0.55 and quarter slices 2.21 +- 0.57 values per puzzle worse than the whole program).
- **Gate S2, builder** (`scripts/tail_test.py`: 1/4, 1/2, 3/4 or all of the program left, from our best programs and from the builder's own builds). Give the builder the same subtasks and compare with the solver, by distance from the targets. A gap that is large on short slices is something a learner can be taught;
  if the gap only appears on whole programs, the subtasks teach nothing the small puzzles did not.
- **Gate S3, learning.** Only if S2 shows a gap: train the choice on subtasks of training puzzles (labels from `dagb expert`), test on unseen long puzzles, first per decision, then complete builds.
  The earlier limit still applies: the builder cannot propose values whose two parts are both missing.
  **Result of S2:** there is a gap, but a perfect teacher choosing among the builder's options closes only about a fifth of it. S3 is not started for this builder.

## Learned helper choice inside cooling (after S2)

The missing moves are new helper values. The cooling engine does add such values, but draws them uniformly from its pool. So the learning moves there: score a helper by size, number of ways to
make it, and divisors, and draw in proportion to the score (`scripts/helper_pool.py` fits it; the change is in our copy of fleongg's engine, Apache 2.0, kept outside git like the original).

- **Gate H1.** `scripts/prior_test.py`: 19 long puzzles that were not used for fitting, same builds, 40 s, two seeds, best of 4 or 16 draws against uniform. Pass: shorter by more than two standard errors.
  Because two versions are tried, a pass is confirmed with new seeds before production.
  **Result: not passed** (4 draws +0.61 +- 0.59, 16 draws +0.97 +- 0.40 values per puzzle, longer). H2 is not started; the learning line is closed.
- **Gate H2.** If H1 passes, repeat DAgger's way: collect labels from states during guided cooling, refit on all labels, test again. Stop when a round does not help.
- **If H1 fails:** the learning line is closed, and the machine goes to production with the best known methods.
