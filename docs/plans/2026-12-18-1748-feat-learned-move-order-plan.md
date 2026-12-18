---
title: "Santa 2026 | Learned move order inside forward Pulse - Plan"
type: feat
date: 2026-12-18
topic: learned-move-order
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
origin: docs/plans/fwd_pulse/dagger_research.md (section f), docs/plans/fwd_pulse/open_paths.md
---

# Santa 2026 | Learned move order inside forward Pulse - Plan

## Goal Capsule

- **Objective.** On practice puzzles that forward Pulse cannot prove within its cap, Pulse returns shorter verified programs at the same CPU. Proofs stay exactly as trustworthy as before.
- **Means.** A learned score orders Pulse's moves and its pause queue. Pruning stays bound-only (KTD1), and labels come from the on-optimal-path oracle of He et al. 2014 (KTD3).
- **Authority.** Owner comments on PR #9 (`mabolivar`) approve or deny every compute run. The user's instructions in chat come first.
- **Stop conditions.**
  - Stop after U1 if oracle ordering shows no headroom (R3).
  - Stop at any gate that fails.
  - Never touch sealed splits, `data/puzzles.csv`, solver defaults or `src/santa/dagger_weights.json`.
- **Execution profile.** One PR on branch `feat/fwd-pulse`. Each compute gate is a separate owner approval.
- **Shared components.** The labeller, feature map and scorer created here (U2–U4) are also used by `docs/plans/2026-12-18-1748-feat-pulse-dagger-policy-plan.md`. They are created only here.

---

## Product Contract

### Summary

Forward Pulse already proves optimality on small instances. On larger ones it returns its best program when the cap ends. This plan teaches Pulse which moves to try first, using the same oracle that makes Pulse exact. Ordering never removes a state, so every proof stays valid. The only question is whether good programs are found sooner.

### Problem Frame

- **Where search time goes.** Gate 1 (`docs/plans/fwd_pulse/gate1/`) proved 56 of 56 completed E certificates. Exact proofs are cheap when 3 or fewer writes remain (under 0.3 s), cost a median 38 s at 4 writes, and reach 238 s or run out of memory at 5.
  - Larger puzzles therefore end with a gap, and the returned program is only as good as the order in which Pulse found it.
- **What the literature says** (`docs/plans/fwd_pulse/dagger_research.md`, section f).
  - He et al. 2014 gained mostly from learned pruning, and their learned node selection added little.
  - Khalil et al. 2016 cut branch-and-bound nodes by 16–36% with an on-the-fly ranking learned from an expensive expert.
  - Neither result transfers automatically. Our search is best-first on an admissible bound, and reordering cannot shrink the set of states a proof must expand. It can only find the incumbent sooner.
  - So the plan first measures whether ordering has headroom at all (U1).

### Requirements

- **R1.** A learned order never changes which states are pruned. The engine's proofs (U = L) with learned order are identical to those with the default order, on every case where both finish.
- **R2.** L stays a valid lower bound at every checkpoint when the learned score changes heap order.
- **R3.** Before any learning, an oracle-ordering run measures headroom on development puzzles.
  - The oracle prioritises the moves of a known-best program.
  - The path continues only if the oracle improves the replayed U at 30 s or 300 s, or the CPU to proof, on a clear majority of development puzzles.
- **R4.** Labels mark a move as positive when it lies on an optimal path from its state: g + 1 + V*(child) = OPT. Labels are exact (proved) or flagged with their gap.
- **R5.** Writes that produce a missing target are always positive and are not learned.
  - BFS confirmed this on 16,694 tiny-case checks with 0 counterexamples. In the relaxed model, moving such a write to the front of any optimal plan keeps its length.
- **R6.** Training uses only synthetic instances and allowed practice-train parents. The 12 gate-2 parents and all sealed splits are excluded.
- **R7.** The final comparison is learned order against default order at matched process CPU (1, 30 and 300 s), on replayed 48-register length.

### Acceptance Examples

- **AE1.** On the 5,430 tiny cases, learned order and default order return the same proved optimum on every case.
- **AE2.** A run capped mid-search reports L ≤ the true optimum, even when the learned score moved a high-ψ state to the front.
- **AE3.** On development puzzles, if oracle ordering does not beat default ordering, the run stops after U1 and records "no headroom".

### Scope Boundaries

- **Non-goals:**
  - Learned pruning. It gives up the proof.
  - Changing the bound rules, the allocator or solver defaults.
  - Any use of hard-tier or sealed puzzles.
- **Considered and not built:**
  - An online Khalil-style model per instance, trained from the expensive LB ranking of the first θ expansions. It imitates the lower bound rather than optimal-path membership, and R4 already targets what matters (time to incumbent). Revisit if U1 shows headroom but offline features fail to transfer.

### Deferred to Follow-Up Work

- Forced target writes as an engine rule. When a missing target is directly computable, expand only that child. This is sound by R5 and compatible with dominance, because the rule depends only on the state. It belongs to the forward Pulse plan, not here.
- Bounded memory in the engine. Gate 1 lost 10 certificates to a worker that grew to 8.7 GB. It also belongs to the forward Pulse plan.

### Outstanding Questions

- **Blocking before U5:** CPU budget for the learned-order comparison. It needs gate 2's per-arm CPU profile.
- **Blocking before U5:** whether the E-split eval parents may be reused for evaluation. Lane D already evaluated on them once. To ask on PR #9.

### Sources

- `src/santa/fwd_pulse.py`: the move list (`_moves`), dive order and heap key.
- `docs/plans/fwd_pulse/dagger_research.md`, sections (e) and (f).
- `docs/plans/frontier/E_split.json`: 106 train and 28 eval parents. 9 of the 12 gate-2 parents are in train and 3 in eval; all 12 are excluded here.

---

## Planning Contract

### Key Technical Decisions

- **KTD1. The score is a tie-break inside ψ.**
  - Default: the heap key becomes (ψ, −score, −g, id), and the dive order becomes (ψ, −score, …).
  - L stays the minimum ψ of the heap head, so R2 holds by construction.
  - Variant, only if U1 shows that within-ψ ties are rare: score as the primary key, with a separate min-ψ structure (a second heap or a ψ histogram) for L.
- **KTD2. One oracle, three uses.** `label(S, g, OPT)` answers whether a move keeps the optimum.
  - Because Q* − V* ∈ {0, 1} in the relaxed model, a move v is positive iff V*(S ∪ {v}) = V*(S) − 1. This is one bounded Pulse call with `initial_U = V*(S)`.
  - When the seeded plan is already optimal, the engine returns no program with the tag "best within T". The labeller must treat L == `initial_U` as proved.
- **KTD3. All optimal first moves in one search.** An all-optima mode prunes only when ψ > U, not ψ ≥ U.
  - After the proof, the root children whose subtree reached length OPT are exactly the positive moves.
  - It is cheaper than one check per child when the menu is large: lane D had about 2,300 candidates per state.
  - **Dominance must be scoped per root child in this mode.** Otherwise the state {a, b}, reached by a-then-b, would drop b-then-a as a duplicate, and child b would lose credit. U2's BFS parity test is the check.
- **KTD4. A linear pairwise ranker on cheap move features.**
  - Features:
    - hits a target;
    - log2 of the value;
    - op;
    - one-step reach to remaining targets;
    - number of remaining targets newly made one-step reachable;
    - ψ of the child;
    - depth.
  - Fitting: deterministic numpy, pairwise logistic loss, one weight vector, query-normalised features as in Khalil et al.
  - No torch, and no write to `dagger_weights.json`.
- **KTD5. Data.**
  - Synthetic instances from the w4 synthetic split contract (`w4_contract.synthetic_split`).
  - Plus E-split train parents, minus the 12 gate-2 parents.
  - A development subset is chosen by sha256 within that pool. The evaluation set is held out per R6 and the open question.

### High-Level Technical Design

```mermaid
flowchart LR
  A[dev puzzles + known-best program] --> U1{U1 oracle order<br/>beats default?}
  U1 -- no --> STOP[record no headroom, stop]
  U1 -- yes --> L[U2 labeller: all-optima Pulse<br/>positives = moves on an optimal path]
  L --> F[U3 features]
  F --> M[U4 pairwise ranker]
  M --> P[U5 Pulse with score tie-break<br/>L = min psi unchanged]
  P --> G{Gate: matched CPU<br/>learned vs default}
```

### Sequencing

U1 is the kill test and runs first. U2–U4 build the shared components. U5 integrates them and carries the gate.

---

## Implementation Units

### U1. Oracle-ordering headroom test

- **Goal:** measure, before any learning, whether a perfect order helps.
- **Requirements:** R3, AE3.
- **Dependencies:** forward Pulse gate 1 verdict.
- **Files:** `scripts/move_order_headroom.py`, `tests/test_move_order.py`.
- **Approach:**
  1. Take development puzzles that have a known-best program: an E incumbent or a beam program.
  2. Run Pulse three times per puzzle: default order; oracle order (moves whose value appears in the known-best program first); anti-oracle order (those moves last).
  3. Record the replayed U at 1, 30 and 300 s, the CPU to proof, and the CPU split between expansions, `decide` calls and completion.
- **Test scenarios:**
  - On a tiny case with a known optimum, oracle order reaches the optimum in no more expansions than default order.
  - All three orders return the same proved optimum on 200 tiny cases.
- **Verification:**
  - The headroom table is committed under `docs/plans/move_order/`.
  - The go/no-go verdict per R3 is posted on PR #9.

### U2. Optimal-path labeller

- **Goal:** `label` and the all-optima mode of KTD2 and KTD3.
- **Requirements:** R4, R5.
- **Dependencies:** U1 passed.
- **Files:** `src/santa/move_labels.py`, `tests/test_move_labels.py`.
- **Approach:**
  1. Compute V*(S) with forward Pulse.
  2. Run the all-optima mode to get the positive set.
  3. Mark target writes positive without search (R5).
  4. Cap every call. A capped call yields its best move as a down-weighted positive plus the gap, never an abstention.
- **Test scenarios:**
  - On all 5,430 tiny cases, the positive set equals the BFS set {v : V*(S ∪ {v}) = V*(S) − 1}.
  - A seeded call whose seed is optimal returns tag proved (KTD2 trap).
  - A capped call returns a flagged label with a positive gap.
- **Verification:** BFS parity holds on all tiny cases.

### U3. Move features

- **Goal:** the feature map of KTD4, shared with the DAgger plan.
- **Requirements:** R4.
- **Dependencies:** none.
- **Files:** `src/santa/move_features.py`, `tests/test_move_features.py`.
- **Test scenarios:**
  - Features are deterministic and identical for the same (S, T, move).
  - Query normalisation maps each feature to [0, 1] within a state.
- **Verification:** unit tests pass.

### U4. Pairwise ranker

- **Goal:** fit and save one weight vector per KTD4.
- **Requirements:** R4, R6.
- **Dependencies:** U2, U3.
- **Files:** `src/santa/move_rank.py`, `tests/test_move_rank.py`, `docs/plans/move_order/weights.json`.
- **Test scenarios:**
  - On a hand-built set, the fitted ranker puts every positive above every negative.
  - Refitting with the same seed gives the same weights.
- **Verification:** the ranking error on the development states is recorded.

### U5. Learned order in Pulse, and the gate

- **Goal:** the KTD1 tie-break in `fwd_pulse.search` behind an option that is off by default, plus the matched-CPU comparison.
- **Requirements:** R1, R2, R7, AE1, AE2.
- **Dependencies:** U4.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`, `scripts/move_order_gate.py`.
- **Test scenarios:**
  - Covers AE1. Proof parity holds on all 5,430 tiny cases with the score on.
  - Covers AE2. A forced cap at every check keeps L ≤ the optimum with the score on.
  - The option off leaves results byte-identical to the current engine.
- **Verification:** gate results are committed and the verdict is posted on PR #9.

---

## Verification Contract

- **Unit tests:** `tests/test_move_order.py`, `tests/test_move_labels.py`, `tests/test_move_features.py`, `tests/test_move_rank.py`. The existing `tests/test_fwd_pulse.py` and `tests/test_fwd_pulse_harness.py` stay green.
- **U1 headroom run:** needs owner approval. Development puzzles only, 3 orders × 300 s each. CPU ceiling to be set in the approval request, after the gate-2 profile.
- **U5 gate:** needs separate owner approval.
  - Pass: learned order's total replayed writes are ≤ default order's at 30 s and at 300 s, with identical proofs.
  - Report wins, ties and losses per puzzle.

## Definition of Done

- U1 verdict recorded. If no headroom, the path is closed with that evidence and U2–U5 are not built.
- If continued: U2–U5 merged on the branch, tests green, the gate run approved and reported.
- No change to defaults, sealed splits or `dagger_weights.json`. Dead-end code removed.
