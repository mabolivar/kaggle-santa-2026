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

> **Split note (2026-12-18).** This plan is now owned by the DAgger session (branch `feat/pulse-dagger`).
> - U1 (the ordering hook and the oracle-ordering headroom test) has moved to the forward Pulse plan as U9, owned by the exact session (`feat/fwd-pulse`).
> - KTD1 below is superseded by that unit. Gate 1 showed that the order that matters is the order of the `decide` calls over a state's children, not the heap key.
> - U2–U5 (labeller, features, ranker, learned scores) stay here. U5 uses the hook through the interface in the forward plan.
> - Updates from gate 1 are on `feat/pulse-dagger`.

## Goal Capsule

- **Objective.** On practice puzzles that forward Pulse cannot prove within its cap, Pulse returns shorter verified programs at the same CPU. Proofs stay exactly as trustworthy as before.
- **Means.** A learned score orders Pulse's moves and its pause queue. Pruning stays bound-only (KTD1), and labels come from the on-optimal-path oracle of He et al. 2014 (KTD3).
- **Authority.** Owner comments (`mabolivar`) on the DAgger PR (#11), or on PR #9, approve or deny every compute run. The user's instructions in chat come first.
- **Stop conditions.**
  - Drop U5 if forward U9 shows no ordering headroom over the decide-budget baseline (R3). U2–U4 still serve the DAgger plan.
  - Stop at any gate that fails.
  - Never touch sealed splits, `data/puzzles.csv`, solver defaults or `src/santa/dagger_weights.json`.
- **Execution profile.** Branch `feat/pulse-dagger` (the DAgger PR (#11)). Each compute gate is a separate owner approval.
- **Shared components.** The labeller, feature map and scorer created here (U2–U4) are also used by `docs/plans/2026-12-18-1749-feat-pulse-dagger-policy-plan.md`. They are created only here.

---

## Product Contract

### Summary

Forward Pulse already proves optimality on small instances. On larger ones it returns its best program when the cap ends. This plan teaches Pulse which moves to try first, using the same oracle that makes Pulse exact. Ordering never removes a state, so every proof stays valid. The only question is whether good programs are found sooner.

### Problem Frame

- **Where search time goes (gate 1, measured; `docs/plans/fwd_pulse/gate1_analysis.md`).**
  - On every slow or capped certificate, Pulse expanded the root once (dive 2) and gave each child a `decide` call, in ascending value order, at a 2,000-node limit. Almost all calls were interrupted.
  - The program came from the one call that succeeded: 181 calls on practice_0178@81, 2,347 on practice_0108@102. Otherwise the program was the first greedy completion, never improved.
  - In 4 slow proofs, L reached the optimum within 0.2 s and the proof waited only for the program. That is the case where ordering could help.
  - The heap was barely used (pushes = 1 on most slow proofs). What matters is the order of the `decide` calls over a state's children, not the heap key (forward plan U9).
  - **Unverified.** A larger `decide` node limit at the root might find the same program without any learned order. Forward U9 measures that baseline before the oracle test, and this plan's U5 waits on that verdict.
- **Proof cost by helpers needed** (h = certified − missing targets):
  - h ≤ 2: under 0.3 s, 44 of 44 proved;
  - h = 3: 12 of 12 proved; 3 under 0.1 s, the other 9 in 14–238 s (median 54 s);
  - h = 4: 2 of 10 proved within 300 s (1.6 s and 113 s).
- **What the literature says** (`docs/plans/fwd_pulse/dagger_research.md`, section f).
  - He et al. 2014 gained mostly from learned pruning, and their learned node selection added little.
  - Khalil et al. 2016 cut branch-and-bound nodes by 16–36% with an on-the-fly ranking learned from an expensive expert.
  - Neither result transfers automatically. Our search is best-first on an admissible bound, and reordering cannot shrink the set of states a proof must expand. It can only find the incumbent sooner.
  - So forward U9 first measures whether ordering has headroom at all.

### Requirements

- **R1.** A learned order never changes which states are pruned. The engine's proofs (U = L) with learned order are identical to those with the default order, on every case where both finish.
- **R2.** L stays a valid lower bound at every checkpoint when the learned score changes heap order.
- **R3.** Before any learning, an oracle-ordering run measures headroom on development puzzles.
  - The oracle prioritises the moves of a known-best program.
  - The path continues only if the oracle improves the replayed U at 30 s or 300 s, or the CPU to proof, on a clear majority of development puzzles.
- **R4.** Labels are partial (as in Khalil et al. 2016).
  - Each labelled state gets one positive: the next helper write of the best program from that state. It is exact when the program is proved, else flagged with its gap.
  - **Exact negatives only where cheap.** In states that prove in under 1 s (in practice h ≤ 2), the all-optima mode gives the full positive set, and every other child is an exact negative.
  - **Elsewhere:** the state has one positive and no labelled negatives. The ranker uses a listwise loss that puts the positive above the other children. Some of those children may be tied-optimal (Q* − V* ∈ {0, 1}), so this is acknowledged label noise, as in behaviour cloning of a single expert move.
  - **Why not "proven negatives" from the same call:** `_lb_full` excludes budgets only up to U − 1 − g − n. A complete exclusion proves a child cannot beat the incumbent, not that it is worse than optimal, so a tied-optimal move would be labelled negative. `Result` also does not expose the LB table.
  - **A sound proven negative** needs an exclusion one budget deeper and an LB-table export from the engine. Request both from the exact session (forward U10) only if the noise above proves to hurt.
- **R5.** Writes that produce a missing target are always positive and are not learned.
  - BFS confirmed this on 16,694 tiny-case checks with 0 counterexamples. In the relaxed model, moving such a write to the front of any optimal plan keeps its length.
- **R6.** Training uses only synthetic instances and allowed practice-train parents. The 12 gate-2 parents and all sealed splits are excluded.
- **R7.** The final comparison is learned order against default order at matched process CPU (1, 30 and 300 s), on replayed 48-register length.

### Acceptance Examples

- **AE1.** On the 5,430 tiny cases, learned order and default order return the same proved optimum on every case.
- **AE2.** A run capped mid-search reports L ≤ the true optimum, even when the learned score moved a high-ψ state to the front.
- **AE3.** On development puzzles, if oracle ordering does not beat default ordering, U5 is dropped and "no headroom" is recorded (forward U9).

### Scope Boundaries

- **Non-goals:**
  - Learned pruning. It gives up the proof.
  - Changing the bound rules, the allocator or solver defaults.
  - Any use of hard-tier or sealed puzzles.
- **Considered and not built:**
  - An online Khalil-style model per instance, trained from the expensive LB ranking of the first θ expansions. It imitates the lower bound rather than optimal-path membership, and R4 already targets what matters (time to incumbent). Revisit if forward U9 shows headroom but offline features fail to transfer.

### Deferred to Follow-Up Work

- Forced target writes as an engine rule, and bounded memory. Both are done in the forward Pulse plan (its U8).

### Outstanding Questions

- **Blocking before U5:** CPU budget for the learned-order comparison. It needs gate 2's per-arm CPU profile.
- **Blocking before U5:** whether the E-split eval parents may be reused for evaluation. Lane D already evaluated on them once. Asked on PR #9 (comment 7848951201), unanswered; re-ask on the DAgger PR (#11).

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
- **KTD2. Labeller = one capped Pulse call per state; exact negatives only in cheap states (R4).**
  - Call `fwd_pulse.search` from S with a per-label cap. The positive is the first helper write of the returned program, after the forced target writes.
  - **Negatives** are exact only in states the all-optima mode covers (KTD3). Elsewhere the other children are unlabelled, and the loss is listwise (R4).
  - **The `initial_U` trap:** until forward U10 lands, a seeded call that returns no program with L == `initial_U` counts as proved, and its label comes from the seed plan.
  - **Why not one call per child:** that costs one `decide` call per child, 150–2,750 calls on gate 1's hard states, most of them interrupted.
- **KTD3. All-optima mode, only where cheap.**
  - Claim: v is positive iff v is computable in one write from S and v belongs to the final value set of some optimal program from S (move v's write to the front).
  - An all-optima mode collects the optimal final sets: it prunes only when ψ > U, with global duplicate removal.
  - It is used only for states proved in under 1 s (h ≤ 2 in gate 1), and BFS parity checks it.
- **KTD4. A linear pairwise ranker on cheap move features.**
  - Features:
    - hits a target;
    - log2 of the value;
    - op;
    - one-step reach to remaining targets;
    - number of remaining targets newly made one-step reachable;
    - ψ of the child;
    - depth.
  - Fitting: deterministic numpy, one weight vector, query-normalised features as in Khalil et al. Pairwise logistic loss on exact positive and negative pairs (cheap states); listwise softmax loss on single-positive states (R4).
  - No torch, and no write to `dagger_weights.json`.
- **KTD5. Data.**
  - Synthetic instances from the w4 synthetic split contract (`w4_contract.synthetic_split`).
  - Plus E-split train parents, minus the 12 gate-2 parents.
  - A development subset is chosen by sha256 within that pool. The evaluation set is held out per R6 and the open question.

### High-Level Technical Design

```mermaid
flowchart LR
  A[forward U9: oracle order vs<br/>decide-budget baseline] --> H{headroom?}
  H -- no --> STOP[drop U5; keep U2-U4 for DAgger]
  H -- yes --> L[U2 labeller: one positive;<br/>exact negatives where cheap]
  L --> F[U3 features]
  F --> M[U4 pairwise ranker]
  M --> P[U5 Pulse with score tie-break<br/>L = min psi unchanged]
  P --> G{Gate: matched CPU<br/>learned vs default}
```

### Sequencing

U2–U4 build the shared components, with no dependency on the exact session. U5 waits on forward U9: the hook, and the headroom verdict. U5 feeds learned scores through the hook and carries the gate.

---

## Implementation Units

### U1. (Moved to forward Pulse plan U9; kept below for the record only)

- **Goal:** add the KTD1 ordering hook to `fwd_pulse.search` (off by default), then measure, before any learning, whether a perfect order helps.
- **Requirements:** R1, R2, R3, AE1, AE2, AE3.
- **Dependencies:** forward Pulse gate 1 verdict and its U8 (bounded memory).
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`, `scripts/move_order_headroom.py`, `tests/test_move_order.py`.
- **Approach:**
  1. **Free look first.** Read gate 1 and gate 2 P-arm traces: when U reached its final value against when the proof closed, and the CPU split. If U lands in the first second on most puzzles, stop here with "no headroom".
  2. Take development puzzles that have a known-best program: an E incumbent or a beam program.
  3. Run Pulse three times per puzzle: default order; oracle order (moves whose value appears in the known-best program first); anti-oracle order (those moves last).
  4. Record the replayed U at 1, 30 and 300 s, the CPU to proof, and the CPU split between expansions, `decide` calls and completion.
  5. Also record whether oracle-ordered Pulse ever beats the program the oracle came from. If it never does, the path's ceiling is that program (often beam), and that goes in the verdict.
- **Test scenarios:**
  - Covers AE1. With the hook on, proofs match the hook off on all 5,430 tiny cases.
  - Covers AE2. A forced cap at every check keeps L ≤ the optimum with the hook on.
  - The hook off leaves results byte-identical to the current engine.
  - On a tiny case with a known optimum, oracle order reaches the optimum in no more expansions than default order.
- **Verification:**
  - The headroom table is committed under `docs/plans/move_order/`.
  - The go/no-go verdict per R3 is posted on PR #9.

### U2. Optimal-path labeller

- **Goal:** the partial labeller of KTD2 and the cheap all-optima mode of KTD3.
- **Requirements:** R4, R5.
- **Dependencies:** none for the code. U2–U4 also serve the DAgger plan, so they are built even if forward U9 finds no ordering headroom.
- **Files:** `src/santa/move_labels.py`, `tests/test_move_labels.py`.
- **Approach:**
  1. Run one capped forward Pulse call from S. The positive is its program's first helper write; the label is exact if proved, else flagged with the gap.
  2. If the state proved in under 1 s, run the all-optima mode; every child outside the positive set is an exact negative.
  4. Target writes are never labelled: they are forced (R5).
  5. A capped call is never an abstention.
- **Test scenarios:**
  - On all 5,430 tiny cases, the all-optima positive set equals the BFS set {v : V*(S ∪ {v}) = V*(S) − 1}. The single positive is in that set, and every exact negative is outside it.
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

### U5. Learned scores through the hook, and the gate

- **Goal:** feed the U4 ranker's scores into the `order=` hook of forward Pulse (forward plan U9, exact session), then run the matched-CPU comparison.
- **Requirements:** R1, R2, R7.
- **Dependencies:** forward U9 merged and its verdict showing headroom over the decide-budget baseline; U4.
- **Files:** `src/santa/move_rank.py`, `scripts/move_order_gate.py`, `tests/test_move_rank.py`.
- **Test scenarios:**
  - Proof parity holds on all 5,430 tiny cases with learned scores on.
- **Verification:** gate results are committed and the verdict is posted on the DAgger PR (#11).

---

## Verification Contract

- **Unit tests:** `tests/test_move_order.py`, `tests/test_move_labels.py`, `tests/test_move_features.py`, `tests/test_move_rank.py`. The existing `tests/test_fwd_pulse.py` and `tests/test_fwd_pulse_harness.py` stay green.
- **Headroom run:** forward U9, the exact session.
- **U5 gate:** needs separate owner approval.
  - Pass: learned order's total replayed writes are ≤ default order's at 30 s and at 300 s, with identical proofs.
  - Report wins, ties and losses per puzzle.

## Review Record

- **Advisor review:** two rounds, in the session of 2026-12-18. Its corrections are applied:
  - the ordering hook moved into U1;
  - the free look before compute;
  - the ceiling check against the oracle's source program;
  - KTD3 restated without per-child dominance;
  - censored label-cost figures withdrawn.
- **Third round (split, 2026-12-18):**
  - KTD1 and U1 moved to forward U9, because the order that matters is that of the `decide` calls.
  - Labels changed to one positive per state, with exact negatives only where the all-optima mode is cheap (advisor: incumbent-relative exclusions are not proofs of non-optimality).
  - Headroom marked unverified until it beats the decide-budget baseline.
- **ce-doc-review:** skipped under the owner's standing "no reviewer agents" rule.

## Definition of Done

- Forward U9 verdict recorded. If there is no headroom, U5 is dropped with that evidence, and U2–U4 continue for the DAgger plan.
- If continued: U2–U5 merged on the branch, tests green, the gate run approved and reported.
- No change to defaults, sealed splits or `dagger_weights.json`. Dead-end code removed.
