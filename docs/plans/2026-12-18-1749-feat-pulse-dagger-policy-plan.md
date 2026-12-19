---
title: "Santa 2026 | DAgger policy with a Pulse expert on the relaxed graph - Plan"
type: feat
date: 2026-12-18
topic: pulse-dagger-policy
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
origin: docs/plans/fwd_pulse/dagger_research.md (sections a-e), docs/plans/fwd_pulse/open_paths.md (path 2)
---

# Santa 2026 | DAgger policy with a Pulse expert on the relaxed graph - Plan

## Goal Capsule

- **Objective.** On held-out practice puzzles that are too large for exact Pulse, a learned constructor produces shorter verified programs than beam search at the same CPU.
- **Means.** DAgger as published (Ross et al. 2011, Alg. 3.1) on value sets with unlimited registers. Forward Pulse is the expert from any state the learner reaches (KTD1–KTD4).
- **Authority.** Owner comments (`mabolivar`) on the DAgger PR (#11), or on PR #9, approve or deny every compute run. The user's instructions in chat come first.
- **Stop conditions.**
  - Gate 2 has run (failed for Pulse): capped Pulse labels are not worth imitating at depth, so deep labels come from B+L (see Outstanding Questions). U3 decides whether exact-label transfer works.
  - Stop if the size-transfer test (U3) fails.
  - Stop under the stop rules of R9.
  - Never touch sealed splits, `data/puzzles.csv`, solver defaults or `src/santa/dagger_weights.json`.
- **Execution profile.**
  - Branch `feat/pulse-dagger`, stacked on `feat/fwd-pulse`, with its own PR (#11, based on `feat/fwd-pulse`).
  - The whole DAgger loop is approved once, as a single run with a fixed iteration count and CPU cap (R8). Iterations are not separate waves.
- **Shared components.** The labeller (`src/santa/move_labels.py`), the feature map (`src/santa/move_features.py`) and the ranker (`src/santa/move_rank.py`) are built by the move-order plan's U2–U4. This session owns that plan too, so build them once, there.
- **Engine.** Forward Pulse belongs to the exact session (`feat/fwd-pulse`). Use it only through the forward plan's "Interface for the DAgger session". Request engine changes on the exact Pulse PR (#10), and do not edit `src/santa/fwd_pulse*.py` or `scripts/fwd_pulse_gate.py`.

## Status and handoff (2026-12-18)

- **Start here:** `docs/plans/pulse_dagger/HANDOFF.md`.
- **Built:** nothing yet for this plan. The engine it relies on is built and tested on `feat/fwd-pulse` (57 tests). Gate 1 has passed on correctness.
- **Measured for this plan (gate 1):** exact labels cost under 0.3 s for h ≤ 2, 14–238 s for 9 of 12 states with h = 3, and are mostly unavailable within 300 s for h = 4 (2 of 10 proved). See the Problem Frame and `docs/plans/fwd_pulse/gate1_analysis.md`.
- **First work, code only, no approval needed:**
  - U1 (relaxed environment);
  - move-order U2–U4 (labeller, features, ranker);
  - U2 (expert wrapper and label store).

---

## Product Contract

### Summary

The owner's loop, done as the papers do it:
1. Pulse solves training instances, and every state on its optimal paths is labelled.
2. A policy learns the next move.
3. The policy builds programs on its own and makes mistakes.
4. Pulse is run again from states the learner actually visited, mistakes included, so the learner gets the right move there.
5. The new labels are pooled, the policy retrained, and the loop repeats.

States are value sets with no register slots. Programs are fitted to 48 registers only at the end, by the frozen allocator.

### Problem Frame

- **Lane D** (`frontier/d-dagger`, verdict "no advancement") is the precedent. It labelled only a narrow window (8 or fewer targets left, first mistake plus 3 steps) and abstained 179 times. Its rollouts collapsed from 44 to 8 to 1 episode.
  - Its learner chose the wrong value 132 times and the expert's value 46 times.
  - Where Pulse can prove the optimum, nothing can beat it. A learned constructor has room to help only where Pulse cannot prove.
- **Two properties of the relaxed model change the design.** Both are recorded in `docs/plans/fwd_pulse/dagger_research.md`, section (e).
  - **A wrong move costs at most one write and never compounds:** Q* − V* ∈ {0, 1}. The expert's earlier plan therefore stays a valid incumbent after a learner mistake.
  - **A write that produces a missing target is always optimal.** BFS confirmed this on 16,694 checks. The learner only has to choose helper values.
- **Label cost (gate 1, measured; `docs/plans/fwd_pulse/gate1_analysis.md`).** By h, the number of helper values the optimal program still needs:
  - h ≤ 2: 44 of 44 proved, all under 0.3 s;
  - h = 3: 12 of 12 proved; 3 under 0.1 s, the other 9 in 14–238 s (median 63 s);
  - h = 4: 2 of 10 proved within 300 s (1.6 s and 113 s).
  - **Caveat:** these are suffix states with 1–5 missing targets. Whole-puzzle states are unmeasured.
- **What the cost means for the design.**
  - Exact labels are cheap only where `decide` already solves the state at inference (h ≤ 2), so a policy adds nothing there.
  - The useful regime starts at h = 3, where an exact label costs about a minute. From h = 4 on, labels are anytime: the best program found, with its gap.
  - Labels are trustworthy: gate 1 had no wrong answer, and an undecided state yields an anytime label, never a wrong one. The risk is coverage, not noise.
- **Main risk: no labels on early decisions.** Learner rollouts on large puzzles get exact labels only near the end, so the early choice of helpers may never be labelled exactly. Mitigations:
  - grow h in a curriculum (R6);
  - use anytime labels flagged with their gap;
  - or accept a policy that helps only in the final phase, and report it as such.
- **Second use of the policy.** In gate 1's capped cases, Pulse's only program was its first greedy completion (13–21 writes against a certified 5), so nothing was pruned. A learned constructor can supply Pulse's first incumbent through forward U10 (`initial_program=`), and its scores can order Pulse's `decide` calls through forward U9 (`order=`).
- **Size is measured in helpers, not targets.** Target writes are forced. What the learner decides, and what makes labels expensive, is the number of helper values still needed.

### Requirements

- **R1. Value-level actions.**
  - The learner chooses the next helper value from all legal new values.
  - Target writes are taken automatically as soon as they are computable.
- **R2. Iteration 1 uses only expert demonstrations** (β₁ = 1). Every state on a proven-optimal Pulse path is labelled.
- **R3. Later iterations: the learner drives the whole rollout** (β_i = 0 for i ≥ 2), up to a cap of 2·U_expert + 4 writes.
  - Labelled states are sampled uniformly over time steps, k per trajectory, as in AggreVaTe Alg. 1 and SaIL.
  - Labelling never stops at the first mistake.
- **R4. Labels come from the shared labeller** (move-order plan, U2, KTD2).
  - Each state gets one positive (the next helper write of the best program from it). Exact negatives exist only where the all-optima mode is cheap (proved in under 1 s); elsewhere the loss is listwise and tied-optimal moves are acknowledged noise.
  - The full set of optimal moves is computed only where the state proves in under 1 s.
  - A capped call yields its best move as a down-weighted positive plus its gap. There are no abstentions.
- **R5. Expert warm start.** From a learner state, the expert starts with an incumbent taken from the expert's earlier plan for that instance, so labels improve with Pulse time and are never worse than that plan.
- **R6. Curriculum by helper count** (retrospective imitation).
  - Training starts with states whose remaining helper count h is small enough for exact labels, and grows h across iterations.
  - Labels beyond the exact regime come from anytime Pulse (flagged, with gap) or from small-limit synthetic instances, where exact labels stay affordable at larger h.
- **R7. Data:**
  - synthetic instances (w4 synthetic split contract);
  - E-split train parents, minus the 12 gate-2 parents;
  - a sha256-chosen development subset;
  - an evaluation set held out per the open question.
- **R8. One approved run.** It has fixed iterations, a fixed label budget per iteration, a total CPU cap, and a log of every iteration.
- **R9. Measures and stop rules.**
  - After each iteration, measure:
    - ε̂, the learner's error rate on fresh labels, measured before training on them. Measure it only on states with full positive sets (all-optima mode); on single-positive states a tied-optimal choice would count as an error;
    - held-out excess over the best known length;
    - completion rate;
    - timeout rate;
    - CPU per label.
  - Stop when ε̂ and held-out excess have not improved for 3 iterations, or the CPU cap is reached, or the timeout rate exceeds 20% in any size stratum.
- **R10. Final comparison against two baselines** at matched process CPU, on replayed 48-register length:
  - beam (`tf_construct(mode="beam")`);
  - a behaviour-cloning arm trained on the same number of labels.
  - A greedy rollout takes milliseconds. The learner arm spends the rest of its budget as policy-ordered Pulse: forward Pulse with the learned scores through the move-order plan's ordering hook. Its result is the best program found.

### Acceptance Examples

- **AE1.** On a training instance where the learner errs at step 3, that state and the states after it receive labels in the next iteration.
- **AE2.** A learner state whose expert call is capped still yields a labelled positive and a recorded gap, never an abstention.
- **AE3.** If the policy trained on states with h or fewer remaining helpers loses to beam on states with h+2 at matched CPU, the run stops after U3.

### Scope Boundaries

- **Non-goals:**
  - Physical-register actions. That is the U6 mapping in the forward Pulse plan, which this path no longer needs.
  - Learned pruning inside Pulse.
  - Any portfolio submission.
- **Considered and not built:**
  - β = 0.5^(i−1) mixing. Mario's best result used it (Ross et al. §5), but it matters when early rollouts waste labels on hopeless states. Our rollouts cannot get stuck, because every move adds a value and target writes are forced. Revisit if early iterations show mostly off-distribution labels.

### Outstanding Questions

- **Gate 2 is done (2026-12-18), and Pulse failed it** (`docs/plans/fwd_pulse/gate2/VERDICT.md`): P 587, beam 532, B+L 457 total writes; 0 proofs; every `decide` call interrupted.
  - **Consequence:** capped Pulse is a poor expert far from the end. For states beyond the exact regime (h ≥ 4), the label is the next helper write of the best known program from that state: B+L, or Pulse warm-started from B+L once forward U10 exists. It is flagged with its gap.
  - Exact Pulse labels stay for h ≤ 3.
  - The U3 baseline is B+L, not B.
- **Answered (gate 1):** the exact-label regime ends at about h = 3 (9 of 12 took 14–238 s); h = 4 is mostly anytime. U3 therefore trains on h ≤ 3 (h = 3 at a cap of about 60 s: exact on 7 of 12 in gate 1, anytime otherwise) and tests transfer to h = 4–5 at matched CPU.
- **Blocking before U3:** the label cost on whole-puzzle (non-suffix) states. Measure it on a few training instances, with approval, before fixing the U3 budget.
- **Blocking before U4:** the total CPU cap, iteration count and label budget. These are set from gate 2's CPU profile and U3's label costs, then approved on the DAgger PR (#11) as one run.
- **Blocking before U5:** whether the E-split eval parents may be reused for evaluation. Lane D already evaluated on them once. Asked on PR #9 (comment 7848951201); unanswered. Re-ask on the DAgger PR (#11).

### Sources

- `docs/plans/fwd_pulse/dagger_research.md`: Ross et al. 2011, AggreVaTe, LOLS, SaIL, retrospective imitation, He et al. 2014, Khalil et al. 2016.
- `src/santa/fwd_pulse.py` (`search`, `initial_U`) and `src/santa/fwd_pulse_alloc.py` (allocation and replay).
- `docs/plans/frontier/D_report.json`, `docs/plans/frontier/D_report_addendum.json` (lane D).

---

## Planning Contract

### Key Technical Decisions

- **KTD1. Expert = `fwd_pulse.search(S, T, limit, cap_s, initial_U)`, wrapped by the shared labeller.**
  - The physical U6 mapping is not on this path.
  - The wrapper treats L == `initial_U` with no new program as proved, and labels from the seed plan.
- **KTD2. Policy = argmax of the shared pairwise ranker over helper candidates.** It is the same model family as the move-order plan, so a gain there is evidence here and vice versa.
  - A small MLP is allowed only if the linear ranker underfits: its training error is within 2 points of its development error while ε̂ has stopped improving.
- **KTD3. Label sampling.**
  - Per learner trajectory, sample k states uniformly over time steps.
  - The expert from each sampled state gets a per-label cap. Exact labels are expected near the end of a trajectory, anytime labels earlier.
  - Per-label cap: 1 s for h ≤ 2 (exact), about 60 s for h = 3 (exact on 7 of 12 in gate 1), and a fixed anytime cap beyond that. Revise from U3's measured costs.
- **KTD4. Aggregation and return.**
  - Fit on the union of all iterations' labels (follow-the-leader).
  - Return the iterate with the best development excess, not the last iterate (Ross et al., Alg. 3.1).
- **KTD5. Evaluation.** Each held-out instance is built by the policy, the program is allocated by the frozen allocator and replayed with `check_program`. A failed construction is scored as a failure, not as the builder's length.

### High-Level Technical Design

```mermaid
flowchart TD
  I1[Iteration 1: Pulse proofs on small instances<br/>label all optimal-path states] --> D[(aggregate labels)]
  D --> FIT[fit ranker, KTD2]
  FIT --> ROLL[learner rollouts, full length<br/>target writes forced]
  ROLL --> SAMP[sample k states per trajectory<br/>uniform over time]
  SAMP --> EXP[Pulse from each state<br/>warm start = expert plan, capped]
  EXP --> D
  FIT --> MEAS{per-iteration measures, R9}
  MEAS -- plateau / cap / timeouts --> STOP[return best dev iterate]
  STOP --> CMP[matched-CPU comparison vs beam and BC, R10]
```

### Sequencing

U1 and U2 can be built before gate 2: they are code only, with no compute beyond unit tests. U3 is the kill test (gate 2 has run). U4–U5 run only after U3 passes and the one-run budget is approved.

---

## Implementation Units

### U1. Relaxed environment and rollout

- **Goal:** a deterministic constructor on value sets that applies forced target writes and asks a policy for helpers.
- **Requirements:** R1, AE1.
- **Dependencies:** none.
- **Files:** `src/santa/relaxed_env.py`, `tests/test_relaxed_env.py`.
- **Test scenarios:**
  - A random policy always terminates within the length cap and returns a relaxed program that replays.
  - A rollout that follows an optimal program step by step reaches its length.
  - Target writes are taken as soon as they are computable.
- **Verification:** the replayed relaxed program is allocated by `fwd_pulse_alloc.allocate` and passes `check_program`.

### U2. Expert wrapper and label store

- **Goal:** KTD1 and KTD3 around the shared labeller, plus an append-only label log keyed by state hash.
- **Requirements:** R4, R5, AE2.
- **Dependencies:** U1, and move-order plan U2. Use `initial_U` with the trap rule until forward U10 provides `initial_program=`.
- **Files:** `src/santa/dagger_pulse.py`, `tests/test_dagger_pulse.py`.
- **Test scenarios:**
  - A seeded call whose seed is optimal is tagged proved.
  - A capped call stores a flagged positive with its gap.
  - Repeated states are answered from the store without a new Pulse call.
- **Verification:** labels on tiny cases equal the BFS positive sets.

### U3. Size-transfer kill test

- **Goal:** behaviour cloning on labels for states with h or fewer remaining helpers, evaluated against beam on states with h+2 at matched CPU (R10's policy-ordered Pulse arm).
- **Requirements:** R6, R10, AE3.
- **Dependencies:** U2, owner approval. (Gate 2 has run; deep labels come from B+L.)
- **Files:** `scripts/dagger_pulse_transfer.py`, `docs/plans/dagger_pulse/`.
- **Test scenarios:**
  - A dry run on 2 tiny instances writes complete records.
  - Refused IDs (sealed or gate-2) are rejected.
- **Verification:** the transfer table and verdict are posted on the DAgger PR (#11). If the learner loses, the path stops here.

### U4. DAgger loop

- **Goal:** iterations per R2, R3 and KTD4, with measures and stop rules per R9.
- **Requirements:** R2, R3, R6, R8, R9.
- **Dependencies:** U3 passed, one-run approval.
- **Files:** `scripts/dagger_pulse_loop.py`, `tests/test_dagger_pulse.py`.
- **Test scenarios:**
  - On a 2-iteration dry run with tiny instances, iteration 2 labels states the learner visited after a mistake.
  - The loop stops when its CPU cap is reached and returns the best development iterate.
- **Verification:** the per-iteration log is committed.

### U5. Matched-CPU comparison

- **Goal:** R10 on the evaluation set.
- **Requirements:** R10, KTD5.
- **Dependencies:** U4, the evaluation-set decision.
- **Files:** `scripts/dagger_pulse_eval.py`.
- **Test scenarios:**
  - A failed construction is scored as a failure, not as a fallback length.
- **Verification:** the comparison table is committed and the verdict posted on the DAgger PR (#11).

---

## Verification Contract

- **Unit tests:** `tests/test_relaxed_env.py` and `tests/test_dagger_pulse.py`, plus the shared-component tests from the move-order plan. Existing Pulse suites stay green.
- **Compute runs:** U3, the U4 loop and U5 each need owner approval on the DAgger PR (#11). The U4 loop is approved once, with its cap.
- **Pass:** the learned constructor's total replayed writes are below beam's at matched CPU on the evaluation set, with 0 invalid programs. Wins, ties and losses are reported per puzzle.

## Review Record

- **Advisor review:** two rounds, in the session of 2026-12-18. Its corrections are applied:
  - size measured by helpers;
  - the exact-label regime as a blocking question;
  - the gate-2 stop condition reworded;
  - matched CPU defined through policy-ordered Pulse;
  - U-ID references fixed;
  - the "27 vs 27" argument dropped.
- **Third round (split, 2026-12-18):**
  - Label cost by h filled in from gate 1.
  - The label form changed to one positive per state, with exact negatives only in cheap states.
  - The engine made the exact session's file, used through the interface.
  - The policy's second use (first incumbent and ordering) added.
- **ce-doc-review:** skipped under the owner's standing "no reviewer agents" rule.

## Definition of Done

- U3 verdict recorded. If it fails, the path is closed with that evidence.
- If it continues: U1–U5 merged on the branch, tests green, the run logged and reported.
- No change to defaults, sealed splits or `dagger_weights.json`. Dead-end code removed.
