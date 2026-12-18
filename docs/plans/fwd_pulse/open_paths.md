# Open paths (2026-12-18)

The objective is unchanged: reduce the verified portfolio from **151,941** (v19b) to **136,746** or less. No path below has changed the portfolio yet.

## 1. Forward Pulse engine (active)

- **What:** one exact and anytime search on the relaxed value-set graph, with unlimited registers. Results are fitted to 48 registers afterwards by the frozen allocator.
  - With no time cap it proves the optimum (U = L).
  - With a cap it returns the best program found, with L and the gap.
- **Plan:** `docs/plans/2026-12-18-1617-feat-forward-pulse-plan.md`. Discussion is on PR #9.
- **Code:** branch `feat/fwd-pulse`, commit 34fed6e.
  - U1–U4, the engine: `src/santa/fwd_pulse.py`.
  - U5, allocation and record: `src/santa/fwd_pulse_alloc.py`.
  - U7, gate harness: `scripts/fwd_pulse_gate.py` and `docs/plans/fwd_pulse/manifest.json`.
- **Verified:**
  - 66 tests pass, 1 skipped.
  - Brute-force parity on all 5,430 tiny cases.
  - 7,052 independent randomized checks with 0 failures.
  - Gate dry runs pass.
- **Next:**
  1. Gate 1: 5,430 tiny cases + 66 E certificates, ceiling 5.5 CPU-h. **Needs owner approval.**
  2. Gate 2: 12 medium practice parents, arms P / B / B+L at 300 s each, 3.0 CPU-h. **Needs separate approval, and runs only after gate 1 passes.**
  3. U6, the physical expert interface. It is no longer needed by path 2 (see below) and is deferred.
- **Open decision:** whether to store the budgets an interrupted `decide` call has fully excluded. This is sound and faster, but the plan's R11 currently forbids it.

## 2. DAgger with Pulse as the expert (design)

- **What:** the owner's loop.
  1. Pulse solves training instances; every state on its optimal paths is labelled.
  2. A policy is trained on those labels.
  3. The policy is rolled out, and it makes mistakes.
  4. Pulse is re-run from the states the learner visited, including mistake states, to get the right move there.
  5. The new labels are aggregated, the policy retrained, and the loop repeats.
  - Everything works on the relaxed graph, with no register slots.
- **Research:** `docs/plans/fwd_pulse/dagger_research.md`, checked against the primary papers: DAgger, SMILe, AggreVaTe, LOLS, Gasse et al., SaIL and retrospective imitation.
  - In the relaxed model a wrong move costs at most one extra write and never compounds.
  - So labels should be sampled along the whole rollout, never only after the first mistake.
  - Pulse from a mistake state can start from the expert's previous plan as its incumbent.
- **Lane D lesson:** lane D (`frontier/d-dagger`, closed: no advancement) labelled only a narrow window and mostly abstained.
- **Plan:** `docs/plans/2026-12-18-1749-feat-pulse-dagger-policy-plan.md`.
- **U6 is not on this path:** with value-set states, `fwd_pulse.search` already runs from any learner state.
- **Next:** U1–U2 (code only). The U3 size-transfer kill test waits on forward Pulse gate 2.
- **Papers:** He et al. 2014 and Khalil et al. 2016 are read (research notes, section f). DART is not yet read.

## 4. Learned move order inside forward Pulse (design)

- **What:** a learned score orders Pulse's moves and its queue. Pruning stays bound-only, so proofs stay exact.
- **Labels:** moves on an optimal path, the oracle of He et al. 2014.
- **Shared components:** this path creates the labeller, features and ranker that path 2 also uses.
- **Plan:** `docs/plans/2026-12-18-1748-feat-learned-move-order-plan.md`.
- **Next:** U1, an oracle-ordering headroom test on development puzzles. It needs owner approval, and the path is killed if a perfect order does not help.

## 3. Owner's Anytime Pulse plan (warm start from saved programs)

- **What:** forward Pulse from a saved beam program (owner comment 7844216570), with incumbent tail reuse, LNS and beam controls, and a cold-start gate last.
- **Status:** planning only.
- **Overlap with path 1:** it shares path 1's bound rules. It could become a warm-start mode of the path-1 engine (`initial_U` already exists) once gate 2 shows whether cold Pulse is competitive.
- **Next:** decide after gate 2.

## Closed

- **Lane D:** frozen DAgger pilot, verdict "no advancement" (PR #1 comment 7845149937).
- **Lane E:** Pulse tiers. Its 66 certificates are reused in gate 1.
