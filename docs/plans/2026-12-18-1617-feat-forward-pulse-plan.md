---
title: "Santa 2026 | Forward Pulse engine - Plan"
type: feat
date: 2026-12-18
topic: forward-pulse
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-brainstorm
execution: code
---

# Santa 2026 | Forward Pulse engine - Plan

## Goal Capsule

**Objective.** Have one search procedure that keeps improving a program while it runs. When it stops, it reports how far from optimal the result can be. When the search closes, that report is a proof of optimality. The same procedure labels states for DAgger. The portfolio objective is unchanged: 151,941 → 136,746 or fewer.

**Means.** A forward Pulse that applies the published Pulse acceleration strategies to arithmetic programs.

**Product authority.** The user decides scope; the PR owner account (`mabolivar`) approves or denies any run. This is a requirements-only plan. It changes no solver default. It authorizes no run, Kaggle submission, scored, reserved or evaluation data access, or full-dataset run.

**Open blockers.** None for planning. Every execution step needs owner approval on the PR.

## Product Contract

### Summary

Build one forward Pulse engine with three behaviours:

- **Unlimited time.** It explores the whole search space implicitly and returns an optimal program with a proof.
- **Time limit.** It returns the shortest program found and the remaining gap.
- **DAgger expert.** It answers from any learner state with its best next write and a proof tag.

The engine works like this:

- It looks two writes ahead, then pauses that line of search.
- It always resumes the paused search with the smallest promise ψ = cost so far + a lower bound that never overestimates.
- It prunes only with rules that cannot remove an optimal program.
- It finds incumbents through its own greedy completion.

### Problem Frame

Our constructors produce good programs but cannot say how good they are.

- Beam keeps a fixed number of candidates per layer. It therefore can never certify optimality.
- The exact reverse search proves only tiny cases: 14 of 14 tiny whole puzzles and 52 of 111 residual suffixes, but 0 of 53 suffixes needing 5 to 9 helpers ([E closeout](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7841622894)).

The M8 comparison ran our earlier "Pulse" variants against beam at 2 s on dev30. Beam won with 7,497 writes against 7,750 to 7,978 ([why beam beat Pulse](../discussions/pulse-acceleration-vs-beam.md)). Those variants lacked three things the papers depend on:

- a lower bound that never overestimates;
- dominance that keeps the cheapest arrival at a state;
- a complete list of moves.

The frozen DAgger pilot needed an expert that answers at every state. Its expert abstained on 189 states, and the pilot did not advance ([D closeout](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7845149937)).

### Key Decisions

- **One engine for anytime search, proof and expert labels.** (session-settled: user-directed — chosen over separate prover and improver engines: with no time limit the search should implicitly cover everything and prove the optimum, and with a limit it returns the best found.) Governs R1, R2, R12.
- **Forward search with a bound table built tightest-first.** (session-settled: user-approved — chosen over bidirectional Pulse now and bound-first iterative deepening: smallest design meeting all requirements, and its state is the DAgger learner's state.) Governs R3, R5, R6.
- **Search without the 48-register limit; allocate registers afterwards.** (session-settled: user-directed — chosen over searching physical register states: registers can be fixed in post-processing, the state shrinks to a set of values, and destination choice disappears from the branching.) Governs R4, R9.
- **Pulse alone supplies the incumbent, through its own completion.** (session-settled: user-directed — chosen over splicing the saved beam program or running a fresh beam: the engine must stand on its own; its own path completion, as in the 2014 and 2020 papers, is allowed.) Governs R7.
- **The expert always answers, with a tag.** (session-settled: user-approved — chosen over proved-only labels and ranked action sets: no state goes unlabeled, and training can weight by the tag.) Governs R12.
- **Exactness first, then anytime quality, at a 5-minute cap on smaller instances.** (session-settled: user-directed — chosen over score-first, proof-first and expert-first gates.) Governs R13, R14, R15.

### Requirements

**Search and bounds**

- R1. With no time limit, the engine either returns a program with a proof of optimality or runs until stopped. A proof requires the conditions in R10.
- R2. With a time limit, the engine returns the shortest program it verified, the upper bound U (that program's length), and the lower bound L at the moment it stopped.
- R3. The move list at every state contains every legal write. A promise score may order the list but never shortens it.
- R4. A state is the set of values computed so far plus the targets already produced. There is no register limit. A move is one write `a op b` over values in the set, within the value limit.
- R5. The engine runs depth-first for 2 writes, then pauses. It always resumes the paused state with the smallest ψ = g + LB(state). Here g is the number of writes so far and LB(state) never overestimates the writes still needed.
- R6. LB(state) starts at the number of targets not yet produced. It is raised by helper budgets that the exact helper oracle (`src/santa/helper_pulse.py`) has fully excluded: excluding budgets 0..k gives LB = n + k + 1. These results are cached in a table, filled from the smallest budgets upward. Overlapping bounds are combined by maximum and never summed.
- R7. At each pause the engine may complete the state greedily, under a CPU share cap. If the completed program is shorter, U drops. Completion never prunes.

**Pruning that keeps exactness**

- R8. A state is pruned only when one of these holds:
  - g + LB(state) ≥ U;
  - another state with a superset of values, the same or more targets produced, and no greater g has already been kept;
  - it is a non-canonical order of two consecutive writes that do not read each other's results.

  Each rule must pass the brute-force check in R13 before it is used for proofs.

**Results, registers and proofs**

- R9. Every program the engine returns is allocated to the 48 physical registers and replayed with `santa.verify.check_program`. U is the replayed length after allocation. Allocation may add writes, for example to recompute a value that did not fit.
- R10. L is the minimum ψ over all paused and active states, or U if none remain. The result is proved optimal only when the replayed U equals L at the same scope (whole puzzle or fixed prefix).
- R11. A timeout returns the last valid L. A pruning or bound result produced by an interrupted sub-search is never cached or used as a proof.

**DAgger expert**

- R12. Called on a learner state with a time limit T, the expert maps the physical state to its value set. It returns:
  - the first write of its best program, as a legal physical write;
  - U and L from that state;
  - the tag `proved` if U = L, otherwise `best within T`.

**Testing**

- R13. Gate 1 (exactness), untimed except for the cap in R15. On tiny cases and small practice instances the engine must agree with brute force and with every known optimum: the 14 tiny whole puzzles, the 52 proved suffixes, and practice_0175 = 4 and practice_0103 = 5. A single disagreement stops the work.
- R14. Gate 2 (anytime quality). At matched total CPU, the engine is no worse than beam in total replayed writes on the chosen small practice instances, checked at 30 s and at the cap.
- R15. Every test run is capped at 5 minutes of CPU per instance. Early tests use smaller practice instances only, and the largest instances are excluded.

### Key Flows

- F1. Untimed proof on a small instance.
  - **Trigger:** a small puzzle with no time pressure beyond the R15 cap.
  - **Steps:**
    1. Descend 2 writes, then pause.
    2. Complete greedily and set U.
    3. Pop the smallest ψ.
    4. Prune per R8 and raise LB per R6.
    5. Repeat until no state has ψ < U, which gives L = U.
  - **Outcome:** an allocated, replayed program tagged proved. Covers R1, R5–R10.
- F2. Anytime run.
  - **Trigger:** a 5-minute cap is reached first.
  - **Outcome:** best replayed program, U, L and the gap U − L. Covers R2, R11.
- F3. Expert label.
  - **Trigger:** DAgger asks about a learner state with a time limit T.
  - **Outcome:** one physical write plus U, L and the tag. Covers R12.

### Acceptance Examples

- AE1. **Covers R2, R7, R10.**
  - Greedy completion at the first pause gives U = 30. Later states have ψ ≥ 24.
  - A completion of length 27 lowers U to 27.
  - At the cap, the smallest open ψ is 25. The output is U = 27, L = 25, gap 2, not proved.
- AE2. **Covers R6, R8, R11.**
  - A state has g = 12 with 13 targets missing, so LB = 13 and ψ = 25. U is 27.
  - The oracle fully excludes helper budgets 0 and 1, so LB = 13 + 2 = 15 and g + LB = 27 ≥ U. The state is pruned.
  - If the oracle is interrupted while testing budget 1, only budget 0 counts: LB = 14 and ψ = 26 < 27. The state stays open.
- AE3. **Covers R9, R10.**
  - The relaxed search finds a 20-write program, and L reaches 20.
  - Allocation fits 48 registers with no extra writes, so U = 20 and the result is proved.
  - If instead allocation needs 2 recomputation writes, U = 22, L stays 20, and the result is not proved. The relaxed optimum is still a valid L for the real puzzle.
- AE4. **Covers R12.**
  - At a learner state the expert finds U = 9 and L = 9: it returns its first write tagged proved.
  - At another state it stops at T with U = 14 and L = 11: it returns its first write tagged best within T, gap 3.

### Scope Boundaries

- Deferred:
  - bidirectional search with path joins (2020 paper);
  - parallel pulses across cores;
  - learned move ordering;
  - incumbent tail reuse from the owner's Anytime plan;
  - wiring the expert into a new DAgger run;
  - larger and scored instances.
- No solver default changes, no submissions, no use of sealed or reserved sets, and no overwriting of `src/santa/dagger_weights.json`.

### Dependencies / Assumptions

- The relaxed optimum is a lower bound on the real 48-register optimum, so relaxation never invalidates L (R10). This is an assumption to confirm in gate 1.
- Relaxed programs can need more than 48 live values. An earlier value-set program needed 92 (`report/bidirectional_pulse_analysis.md` §0 item 5). On large puzzles, allocation may cost writes. Smaller instances are expected to fit, but this is unmeasured.
- The helper oracle answers in the unlimited-register relaxation, which matches R4.

### Outstanding Questions

**Deferred to Planning**

- Which practice instances count as "smaller", and how many to use. Owner plan R6 suggests up to 12, stratified by helper allowance 2, 3–4 and 5–6, with tiny whole puzzles as controls.
- How the move list is ordered for promise, how the bound table is keyed, and how the greedy completion and its CPU share are chosen (R5–R7).
- Which register allocator to use (R9), and whether a live-value count should act as an ordering tie-break (never as a prune).
- The exact matched-CPU protocol against beam (R14), reusing the owner plan's R7–R8 accounting where it applies.

### Sources / Research

- Lozano & Medaglia 2013, *On an exact method for the constrained shortest path problem*: depth-first pulse; infeasibility, bound and dominance pruning.
- Bolívar, Lozano & Medaglia 2014, *Acceleration strategies for the WCSPP-R*:
  - path completion (§3.2);
  - pulse queue with depth limit δ = 2 (§3.3);
  - best-promise order (§3.4);
  - measured effects: queue −65.8% time, best promise about 8× over min-cost order (Tables 4–5).
- Lozano, Duque & Medaglia 2016, *An exact algorithm for the ESPPRC*: bounding scheme solved tightest resource levels first (§4.2, Alg. 3); rollback pruning (§4.3).
- Cabrera, Medaglia, Lozano & Duque, *An exact bidirectional pulse algorithm for the CSP*: path joins; minimum-resource completion produced about 70% of incumbent updates (§5.2). Deferred here.
- Existing code to reuse or compare:
  - `src/santa/p5_pulse_order.py`: forward queue with δ = 2, sound superset dominance, completion;
  - `src/santa/helper_pulse.py`: exact helper oracle;
  - `src/santa/target_pulse.py`: exact reverse search, beam and M8 modes.
- Earlier analyses: `report/pulse_strategies.md`, `report/bidirectional_pulse_analysis.md`, `docs/discussions/pulse-acceleration-vs-beam.md`.
- Owner's Anytime Pulse plan, PR #1 comment 7844216570 (planning only). This plan adopts its bound rules (its R4–R5) and drops tail reuse.
