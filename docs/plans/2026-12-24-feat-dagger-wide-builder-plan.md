---
title: "Santa 2026 | DAgger builder with a wide action space - Plan"
date: 2026-12-24
type: feat
topic: dagger-wide-builder
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Santa 2026 | DAgger builder with a wide action space - Plan

## Goal Capsule

- **Objective.** A lower verified total for our own-work submission file, mainly on puzzles whose programs are 130 writes or longer.
- **Means.** A builder trained in the DAgger family that produces better starting programs for the slow cooling (KTD1-KTD5).
- **Authority.** The user's chat messages, then this plan, then `docs/plans/frontier/DAGGER_DESIGN.md`.
- **Execution profile.** The user asked for implementation and validation to the end without questions (24 Dec). Branch `feat/fwd-pulse`. No merge.
- **Stop.** A gate below fails and its named fallback also fails; then record the negative result and use the machine on the best known method.

## Product Contract

### Requirements

- R1. Only our own programs and practice puzzles feed training, teachers and starts. Public programs are for comparison only.
- R2. Sealed ids, the frontier holdout and practice_0023 never enter training, tuning or testing.
- R3. Every reported program passes `santa.verify.check_program` with 48 registers.
- R4. The deciding measure is length after a fixed cooling, at equal total CPU per puzzle, on puzzles not used for training or selection.
- R5. `src/santa/dagger_weights.json`, solver defaults and `fullpass/out/submission.csv` stay unchanged. Program files stay out of git.

### Scope

In: builder, training loop, validation, and applying the result to all puzzles if it wins. Out: uploads, merging, learning from public programs.

## Planning Contract

### Key Technical Decisions

- KTD1. **New C++ builder** (`cpp/dagb.cpp`) on value sets, registers ignored. Training needs thousands of complete builds; the Python one takes about 8 s each.
- KTD2. **Wide actions**: families 1-4 of the design note. Measured coverage of harder steps: about half today, 81-96% with these.
- KTD3. **Learn the final choice** among the searched candidates (cost found by search plus a learned term), not a full ranking.
- KTD4. **Labels by deviation and completion** (LOLS / AggreVaTe): from a learner state, force each candidate, finish with the learner, record the cost.
- KTD5. **Loss is linear in cost**: expected cost under a softmax over the scores. One early change alters everything after it, so a single completion is
  noisy; with a linear loss that noise averages out, whereas "copy the best of 8 noisy results" is biased. The pairwise loss is the comparison arm.
- KTD6. **Splits** (`scripts/dag_data.py`): 48 validation, 48 test (16 per length band each), 628 training puzzles, plus practice puzzles if needed.

### Assumptions

- A shorter raw start tends to give a shorter cooled program. Untested; U2 tests it first, because everything rests on it.

## Implementation Units

### U1. Builder at least as good as the old one
- **Files:** `cpp/dagb.cpp`, `scripts/dag_data.py`. **Test:** raw total on validation against pi7 without register limit; replay of every program.
- **Gate:** no worse than pi7. **Fallback:** keep pi7's search settings and add only the families that help.

### U2. Do better starts give better cooled programs?
- **Files:** `scripts/dag_eval.py`. **Test:** same cooling from pi7 raw, new raw, and our uncooled programs.
- **Gate:** within a puzzle, starts with fewer values end shorter. **Fallback:** train on the cooled length of short coolings, or report that starts do not matter.

### U3. Label collection and training
- **Files:** `cpp/dagb.cpp` (collect), `scripts/dag_train.py`. **Test:** held-out expected cost falls against no learned term; both losses on the same labels.

### U4. DAgger loop
- **Test:** each round's policy on validation. Stop after three rounds without improvement. Keep the best round, as in the paper.

### U5. Validation
- **Test:** the 48 test puzzles once, R4 measure, against cooling our current starts for the same time.

### U6. Use it
- If U5 wins: build and cool all eligible puzzles, merge per puzzle with our best own file, verify. If not: record it, and run the 10-hour cooling of the 242 medium programs.

## Verification Contract

- `python -m pytest -q` for the touched Python; replay of all programs with `check_program`; totals recomputed from disk.
- No separate review agents: the user asked for none ("Keep things simple; no reviewer agents").

## Definition of Done

- Results with sample sizes, wins and losses in `docs/plans/frontier/RESULTS.md`, whichever way they go; code and plan pushed; best own-work file sent to the user.

## U5 as run (written before the test, 24 Dec 07:05 UTC)

The 48 test puzzles, once. Both arms get 300 seconds of CPU per puzzle on top of our best file `own_v27`; score = checked program length, never worse than `own_v27`.

- **Continue:** cool our best program for 300 s (normal settings, new seed).
- **New builds:** two group-search builds (weights `w_es1`, noise 0.2, seeds 1 and 2), 135 s each, then `fit48` for 15 s on each result that does not fit 48 registers.

Expected from the 20-puzzle comparison: new builds win at 190+ writes; continuing wins at 130-189. Under 130 no expectation.
Decision: the production run uses new builds in every band where they save more writes than continuing, and continues our own programs elsewhere.

**Outcome (24 Dec 09:09 UTC):** new builds saved 134 writes, continuing 82. New builds won at 190+ (65 against 24) and under 130 (23 against 11); 130-189 was a tie (46 against 47), so it keeps continuing. Table and limits in `docs/plans/frontier/RESULTS.md`.

## U6 as run

`scripts/dag_prod.sh`, start `own_v30` (137,369), 4 threads: 190+ writes with two new builds (seeds 3 and 4), then 130-189 continued for 300 s, then 60-129 with two new builds. About 18 hours in total; every batch is replayed and merged, so it can stop at any point.
