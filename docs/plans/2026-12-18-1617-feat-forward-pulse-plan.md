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

**Open blockers.** None for building the code. Each gate run in the Verification Contract needs owner approval on PR #10 before it starts.

**Stop conditions.**
- Any disagreement with brute force or with a known optimum (R13).
- Any accepted program that fails replay.
- Any cap overrun.

**Execution profile.**
- Branch `feat/fwd-pulse`, with its own PR (#10, the "exact Pulse" PR). PR #9 (`discuss/pulse-acceleration`) stays the discussion of origin.
- Gate runs and their outputs are separate approved steps. The implementer stops after each gate and reports on the exact Pulse PR (#10).
- Since 2026-12-18 this work is split from the DAgger work, which lives on `feat/pulse-dagger` (see "Status and handoff" below).

## Status and handoff (2026-12-18)

- **Start here:** `docs/plans/fwd_pulse/HANDOFF.md`. It lists the rules, data, commands, approvals and open questions for a new session.
- **Built:**
  - U1–U5, U7 and U8 are implemented and pass their unit tests. U8 is the memory fix: compact queue, forced target writes, queue cap and isolated gate workers.
  - U6 (the physical expert) is deferred: the DAgger path uses value-set states and calls `search` directly.
- **Gate 1:**
  - **Gate 1 passes its pass rule:**
    - 5,430 tiny cases with 0 disagreements;
    - 66 of 66 certificates with L ≤ certified ≤ U (58 proved, 8 capped, all with h = 4);
    - every program replays.
  - **Robustness only after U8.** The pre-U8 engine ran 3 certificates out of memory.
  - **Engines are mixed:** 61 certificates ran on 3eb060e, the last 5 on f67bd99. See `docs/plans/fwd_pulse/gate1_analysis.md`.
- **Gate 2: run 2026-12-18 on the user's approval. It FAILED its pass rule** (`docs/plans/fwd_pulse/gate2/VERDICT.md`).
  - Total writes at 300 s over the 12 parents: P (Pulse) 587, B (beam) 532, B+L (beam + value LNS) 457.
  - P against beam: 0 wins and 12 losses. 0 proofs.
  - Every `decide` call was interrupted; every incumbent came from greedy completion.
  - Cold Pulse is not a whole-puzzle solver. Priority moves to U10 (warm start from a B+L program) and to Pulse on short suffixes.
- **Owner's A2/A1 (comment 7857388132 on #1): run 2026-12-19 on the user's approval; both are negative** (`docs/plans/fwd_pulse/a1a2/VERDICT.md`).
  - Totals at cap over the same 12 parents: production beam 538, matched beam 539, ranked DFS 592, recipe DFS 604, forward DFS (both orders) 612, the seed.
  - Beam stays the backward constructor. Forward DFS needs multi-step lookahead. Everything is far behind B+L (457).
- **What gate 1 taught:**
  - On every slow or capped certificate, the forward queue contributed nothing. Programs came from the first greedy completion or from one feasible `decide` call among hundreds of interrupted ones.
  - Proof cost rises sharply with h, the number of helper values needed: under 0.3 s for h ≤ 2; 14–238 s for 9 of 12 at h = 3; 2 of 10 proved within 300 s at h = 4.
- **Split of work:**
  - **This plan (exact session):** U8, U9–U11, gate 1 on U8, gate 2, the engine files and the gate harness.
  - **DAgger plan and the move-order plan's learning units (DAgger session, `feat/pulse-dagger`):** labeller, features, ranker and the DAgger loop.
  - **Interface:** the DAgger session calls the engine only through the interface in "Interface for the DAgger session" below. It requests engine changes on this PR and never edits `src/santa/fwd_pulse.py`, `src/santa/fwd_pulse_alloc.py` or `scripts/fwd_pulse_gate.py`.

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
  - it is a non-canonical order of two consecutive writes that do not read each other's results, and dominance is off (see KTD3).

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

**Deferred to Implementation**

- The exact promise score used to order the move list, beyond the minimum set in KTD5. Ordering never affects exactness (R3).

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

## Planning Contract

### Key Technical Decisions

- **KTD1. A new module, separate from P5 and `target_pulse`.**
  - It goes in `src/santa/fwd_pulse.py`.
  - It reuses the arithmetic helpers (`santa.arithmetic.pair_results` and `make_value`), the oracle `santa.helper_pulse.decide`, the allocator and the verifier.
  - P5 is not extended. Its moves are "build target t" with a top-k planner, and its state is a physical `Machine`. Both conflict with R3 and R4.
  - Covers R3, R4.
- **KTD2. State = (S, A, g).**
  - S is the frozenset of values computed so far, starting values included.
  - A is the set of targets ever produced. In the relaxed model A = T ∩ S. For expert calls (R12), A also holds targets produced earlier and then overwritten.
  - A move is a result r = x op y, with x and y in S, r legal and within the limit, and r not already in S. A move that rewrites an existing value cannot change the state, so excluding it keeps the list complete.
  - Covers R3, R4.
- **KTD3. Canonical order.**
  - Write the last two writes as w1 = (r1 from x1, y1) and w2 = (r2 from x2, y2). If r1 is not an operand of w2, swapping them gives the same state at the same cost.
  - Keep only the order in which r1 < r2.
  - This is partial-order reduction on value sets. It must pass the BFS check in U1 before proofs rely on it.
  - **Never combined with dominance (decided 2026-12-18).**
    - Each rule is sound on its own, but together they lose the soundness proof.
    - Canonical order makes the allowed next writes depend on the last write, not only on the state. Dominance compares states only.
    - A dominated state X can be dropped while its dominator X' forbids X's optimal next write m (m independent of the last write of X', with a smaller key). Reordering that path into canonical form moves m earlier, through other states that dominance may also have dropped.
    - The papers never meet this: their pulses move on a fixed graph whose successors do not depend on history.
  - **Rule.** Canonical order is allowed only when dominance is off: the U1 iterative-deepening search and ablations. The engine default is dominance on, canonical order off.
  - **Later option, only if profiling shows the duplicate orders cost real time.** Restricted dominance: X' may drop X only if X' allows every write X allows, for example both arrived by the same last write. It is provably sound but prunes less. It would need its own BFS parity run before any proof relies on it.
  - Covers R8.
- **KTD4. Dominance store.**
  - Labels are kept per |S| bucket. A new state (S, A, g) is dropped if a stored (S', A', g') has S' ⊇ S, A' ⊇ A and g' ≤ g.
  - The number of labels per A-mask is capped at R (default 64). Evicting a label only weakens pruning, never exactness, as in the 2013 paper's limited memory.
  - Covers R8.
- **KTD5. Lower bound and the tightest-first table.**
  - LB(S, A) = max(n, n + k + 1), where n = |T − A| and k is the largest budget fully excluded by `decide` on the query (starts S, goals T − A).
  - Budgets are tried 0, 1, 2, … and only up to the allowance a = U − 1 − g − n, since excluding 0..a prunes the state.
  - Results go into a table keyed by S. A state S' ⊆ S with the same goals inherits S's exclusions, because whatever S' can build, S can also build. This is the 2016 bounding matrix in subset form.
  - Only complete `decide` answers are stored (R11).
  - Move ordering: ψ of the child, then targets newly produced, then the result value. Deterministic.
  - Covers R5, R6, R11.
- **KTD6. Pause queue and global L.**
  - The depth-first dive spans 2 writes. On pause, the state goes into a heap keyed by (ψ, −g, insertion id).
  - L = min ψ over the heap and the active dive stack, or U when both are empty.
  - States pruned by dominance are left out of L because their dominator covers them. States pruned by bound have ψ ≥ U.
  - Covers R5, R10.
- **KTD7. Completion at pauses.**
  - Run `target_pulse.Constructor` greedy rollout with starts = S on the residual targets T − A. The prefix plus the rollout is a relaxed program, scored by its write count.
  - It runs only when the time since the last completion exceeds a share of elapsed CPU: completions may use at most 20% of the cap. The share is borrowed from the owner plan's R7.
  - It never prunes.
  - Covers R7.
- **KTD8. One frozen allocator.**
  - Use `rank_schedule.schedule_squeeze`, the wave-4 frozen allocator rule ("one frozen deterministic allocator for all arms", `docs/plans/w4_manifest.json` → `allocator`).
  - It is applied to every arm's program. U is always the length returned by `santa.verify.check_program`.
  - Covers R9.
- **KTD9. Expert mapping.**
  - The learner's physical registers give S (live values). The targets ever produced give A.
  - The best program's first relaxed write becomes a physical write. Its destination is the first empty register. If none is empty, it is the register whose value is not read again in the best program and is not an unproduced target. If no such register exists, the call returns tag `best within T` with the next write chosen by allocating the whole best suffix.
  - Covers R12.
- **KTD10. Test instances (R15).**
  - **Brute-force set:** the 5,430 tiny cases of `tests/test_target_pulse.py`: starts of size 1–2 from 1..10, 1–3 targets, limit 10. The reference is `tests/pulse_reference.py::relaxed_writes`.
  - **Known-optimum set:** the 66 E certificates, every one with U = L.
    - 22 come from tiny practice parents (14 whole puzzles proved plus suffixes) and 44 from non-tiny residual suffixes.
    - The file is `docs/plans/frontier/E_certified.jsonl` at commit 333fa5a8 on `frontier/e-pulse-tiers`, sha256 `9274df17…19762`.
    - It is copied into the gate harness and checked by hash.
  - **Anytime set:** the 12 medium eligible practice parents from `E_eligible.json` (`nontiny_eligible` ∩ tier `medium`, 7–11 targets): practice_0006, 0024, 0114, 0116, 0118, 0136, 0146, 0159, 0166, 0170, 0186, 0198.
  - Excluded: all `hard`-tier puzzles (the largest), `val_pool`, `practice_val_once`, and anything scored, reserved or sealed.
- **KTD11. Matched-CPU arms for gate 2 (R14).** Every arm gets the same 300 s CPU per instance, measured with `time.process_time`, including setup and allocation. Checkpoints are at 1, 30 and 300 s. The arms are:
  - (P) forward Pulse;
  - (B) `tf_construct(mode="beam")` for the full 300 s;
  - (B+L) `tf_construct(mode="beam")` for 30 s, then `value_lns.improve` for the remaining 270 s. This is the LNS control borrowed from the owner plan.

### High-Level Technical Design

```text
root (S0, A0, g=0) ─┐
                    ▼
     ┌──── pop min ψ from heap ◄────────────────────────────┐
     │          │                                            │
     │   dive ≤ 2 writes: complete move list (KTD2), ordered │
     │     each child: dominated? (KTD4; no canonical KTD3)  │
     │                 g + LB ≥ U ? (KTD5, U2 table)         │
     │          │ survivors                                  │
     │   at depth 2: pause ──► push (ψ, …) ──────────────────┘
     │          │
     │   completion if CPU share allows (KTD7) ─► allocate + replay (KTD8) ─► U drops?
     ▼
 stop when heap empty (L = U, proved) or cap reached (return U, L, gap)
```

### Assumptions

- The relaxed write count is never longer than the real optimum, so relaxed L is a valid real L (R10). This is checked indirectly by gate 1: no E certificate may come out with L > U.
- 300 s is enough for the tiny and E-certificate cases. If not, those cases end with a gap and are reported, not retried.

### Sequencing

U1 → U2 → U3 → U4 → U5 → U6, with U7 in parallel after U1. Gate 1 needs U1–U5 and U7. Gate 2 also needs gate 1 to pass. U6 (expert) is not on the gate path.

Added after gate 1: U8 (done) → a full gate 1 rerun on the U8 engine (approval) → U9 (ordering hook, decide-budget baseline and oracle headroom; its measurement needs approval) → U10 (warm start and checkpoint) → gate 2 (approval) → U11 only if U9 or gate 2 shows the bound side is the bottleneck.

## Implementation Units

### U1. Relaxed state, complete moves, canonical order

- **Goal:** enumerate the state and move list of KTD2, with the canonical order of KTD3.
- **Requirements:** R3, R4, R8.
- **Files:** `src/santa/fwd_pulse.py` (new), `tests/test_fwd_pulse.py` (new).
- **Approach:** a plain recursive search with iterative deepening on the write budget. No queue or bounds yet.
- **Test scenarios:**
  - On all 5,430 tiny cases, the minimum write count equals `relaxed_writes`, both with and without canonical order.
  - With canonical order on, expansions are no higher than with it off.
- **Verification:** `python3 -m pytest tests/test_fwd_pulse.py -k u1`.

### U2. Dominance store

- **Goal:** the superset labels of KTD4.
- **Requirements:** R8.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`.
- **Test scenarios:**
  - BFS parity on the 5,430 cases with R = 1, 4, 64 and unbounded, with canonical order off.
  - Asking for canonical order and dominance together raises an error (KTD3).
  - A hand case where a cheaper superset arrives second still prunes the costlier first arrival's descendants.
- **Verification:** `pytest -k u2`.

### U3. Lower bound and table

- **Goal:** LB and the subset-inheriting table of KTD5 on top of `helper_pulse.decide`.
- **Requirements:** R5, R6, R11.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`.
- **Test scenarios:**
  - LB ≤ true remaining writes, by BFS, on the 5,430 cases at every visited state.
  - An interrupted `decide` (tiny `Limits`) is not stored.
  - A subset state inherits its superset's exclusions.
- **Verification:** `pytest -k u3`.

### U4. Pause queue, global L, completion, time cap

- **Goal:** the anytime loop of KTD6 and KTD7, with a hard CPU cap.
- **Requirements:** R1, R2, R5, R7, R10, R11.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`.
- **Test scenarios:**
  - With no cap: L = U = BFS optimum on the 5,430 cases.
  - With a tiny cap: L ≤ optimum ≤ U, and L never decreases between checkpoints.
  - Completion CPU stays ≤ 20% of elapsed CPU after the first call.
- **Verification:** `pytest -k u4`.

### U5. Allocation, replay, result record

- **Goal:** allocate and replay per KTD8. Emit one result record per run: id, scope, U, L, tag, program, replay sha256, CPU, expansions, prunes by rule, checkpoint trace.
- **Requirements:** R9, R10.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`.
- **Test scenarios:**
  - Every returned program passes `check_program`.
  - A relaxed program needing more than 48 live values yields U > relaxed length and the tag `best within T` (constructed case).
- **Verification:** `pytest -k u5`.

### U6. Expert interface

- **Goal:** `expert(puzzle, physical_registers, produced, T)` returns (physical write, U, L, tag), per KTD9.
- **Requirements:** R12.
- **Files:** `src/santa/fwd_pulse.py`, `tests/test_fwd_pulse.py`.
- **Test scenarios:**
  - On tiny practice states, the returned write is legal on the physical state.
  - Applying it and continuing with the best program replays to U.
  - At least one state carries each tag.
- **Verification:** `pytest -k u6`.

### U7. Gate harness

- **Goal:** `scripts/fwd_pulse_gate.py` runs one gate from a frozen manifest. It enforces the 300 s cap per instance and arm, writes JSONL results plus a CPU ledger, and refuses IDs outside KTD10.
- **Requirements:** R13–R15.
- **Files:** `scripts/fwd_pulse_gate.py`, `docs/plans/fwd_pulse/manifest.json`, `docs/plans/fwd_pulse/E_certified.jsonl` (hash-checked copy).
- **Test scenarios:**
  - A dry run with a 1 s cap on 2 tiny IDs writes complete records.
  - An excluded ID is refused.
  - The manifest hash is checked at start.
- **Verification:** `pytest tests/test_fwd_pulse.py -k u7`.

### U8. Bounded memory, forced target writes and a robust harness (added after gate 1)

- **Goal:** keep a single search within a fixed memory budget, and keep the gate harness running when one worker dies.
- **Why:**
  - Gate 1's first pass lost its 10 hardest certificates when one worker reached 8.7 GB and the out-of-memory killer broke the process pool.
  - On practice_0010@124, Pulse made 1,533 expansions but queued 2,464,970 states. Each queued state keeps full copies of its value set, and almost every `decide` call was interrupted, so few states were pruned.
- **Approach:**
  1. Store queued states as a parent link plus one new value, and rebuild S when a state is popped.
  2. Apply forced target writes: when a missing target is directly computable, that write is the only child. This is sound (16,694 BFS checks) and compatible with dominance, because it depends only on the state.
  3. Add a queue memory cap. When it is reached, stop with the current U and L, tagged capped.
  4. Make the harness record a dead worker as an incomplete row and continue.
  5. Run P arms one at a time per worker, under a memory limit.
- **Test scenarios:**
  - Brute-force parity on all 5,430 tiny cases with forced writes on.
  - A forced memory cap returns L ≤ optimum.
  - A worker killed mid-task yields an incomplete row and the remaining tasks still run.
- **Verification:** a re-run of gate 1's 66 certificates finishes with no out-of-memory kill. This needs owner approval.
- **Status (implemented, not yet verified on certificates):**
  - Queued states are compact. Each holds a parent link and its last write, and S is rebuilt when the state is popped. On a synthetic case with 30 starting values, memory per queued state fell from about 2.0 KB to 0.38 KB.
  - Forced target writes are on by default (`forced=True`) and are ignored when canonical order is on.
  - `max_queue` defaults to 3,000,000 heap entries. At the cap the search stops with `cap_reason=memory`; no state is dropped, so L stays valid.
  - The harness runs every job in its own forked worker, under an address-space limit clamped to any outer `ulimit`. A worker that dies, runs out of memory or raises becomes an `incomplete` row, and the summary counts these separately.
  - Tests: 57 pass in `tests/test_fwd_pulse.py` and `tests/test_fwd_pulse_harness.py`.

### U9. Ordering hook, decide-budget baseline and oracle-ordering headroom (moved here from the move-order plan's U1)

- **Goal:** let a caller choose the order in which Pulse evaluates children, then measure whether any order can help before anyone trains a model.
- **Why:**
  - On the slow gate 1 certificates, the root was expanded once and its children got a `decide` call each, in ascending value order. The program arrived from the one call that succeeded (181 calls on practice_0178@81).
  - The heap was barely used (pushes = 1 on most slow proofs). The order that matters is therefore the order of the `_lb_full` calls inside `_expand`, not only the heap key.
- **Approach:**
  1. **Hook.** Add `order=None` to `search`: `order(S, T, g, candidates) -> list[float]`, where a higher score is tried first. The score is used in two places:
     - it sorts the children before the `_lb_full` loop in `_expand`;
     - it breaks ties in the heap key, which becomes (ψ, −score, −g, id).
     - The hook never prunes, so L and the proofs stay unchanged.
  2. **Decide-budget baseline, run first.** Before any oracle test, measure what a bigger exact budget does on the same certificates: one root `decide` call with node limits doubling from 2,000 up to the cap, and Pulse with `decide_limits` of 8,000 and 32,000.
     - If the baseline finds the certified program as fast as an oracle order would, the headroom is in the budget, not in the order. Record that, and that the move-order path loses its main motivation.
  3. **Oracle headroom.** On the 19 slow gate 1 certificates (CPU > 1 s or capped; listed in `gate1_analysis.md`), run Pulse with:
     - the default order;
     - an oracle order (values that appear in the certified program first);
     - an anti-oracle order (those values last).
     - Record the CPU to the certified U, the CPU to proof, and the number of `decide` calls.
     - Also record whether oracle-ordered Pulse beats the stored program on any puzzle outside the certificate set.
- **Test scenarios:**
  - With the hook off, results are identical to the current engine.
  - With any hook, proofs match on all 5,430 tiny cases, and a forced cap keeps L ≤ the optimum.
  - An oracle hook on a tiny case reaches the optimum in no more `decide` calls than the default.
- **Verification:**
  - Unit tests only, without approval.
  - The baseline and headroom runs need approval. Ceiling: 19 certificates × (3 baseline arms: root doubling, 8,000 and 32,000 nodes; + 3 order arms) × 300 s = 9.5 CPU-h. Expected far less, since most arms stop at the proof.
  - Results go to `docs/plans/fwd_pulse/u9/`, and the verdict goes on the exact Pulse PR (#10).

### U10. Warm start, external incumbent and checkpoint

- **Goal:** let Pulse start from a known program and resume a stopped run.
- **Why:**
  - In the 3 capped gate 1 cases, and 3 of the U8 reruns, the only program was the first greedy completion (13–21 writes against a certified 5). With U that loose, nothing was pruned.
  - `initial_U` gives only a length. When that length is already optimal, Pulse returns no program and the tag "best within T" (the `initial_U` trap).
  - A crashed or capped run loses everything it learned.
- **Approach:**
  1. **`initial_program=`:** a relaxed program that becomes the incumbent. It is returned if nothing shorter is found, and it is tagged proved if L reaches its length.
     - This is also the entry point for a learned constructor from the DAgger session.
     - `initial_U` is kept for compatibility.
  2. **Checkpoint:** write the best program, L, and the LB table's complete exclusions to JSON when the cap fires, and accept them back in `resume=`.
     - The queue is not saved; it is rebuilt from the root.
     - Complete exclusions are proofs about S, so reusing them is sound.
- **Test scenarios:**
  - With `initial_program` set to an optimal program, the result is proved and returns that program.
  - A resumed run gives the same answer as an uninterrupted one on tiny and medium cases.
  - A checkpoint from another puzzle is refused (hash of starts, targets and limit).
- **Verification:** unit tests. Any run on certificates or practice puzzles needs approval.

### U11. Bound-side budget (only if U9 or gate 2 calls for it)

- **Goal:** spend `decide` effort where it closes the bound.
- **Why:** on practice_0187@188 (U8 rerun), the optimal program was found at 0.014 s, but L stayed 4 against a certified 5. Every one of 1,940 `decide` calls was interrupted at 2,000 nodes. More calls at the same small limit did not help.
- **Approach:** to be fixed by U9's baseline. Candidates:
  - an iteratively doubled node limit per state;
  - a larger budget for the root and the first dive level only;
  - storing an interrupted call's fully excluded budgets (the open R11 decision, first raised on PR #9; re-ask on PR #10).
- **Verification:** unit tests. Any run needs approval.

## Interface for the DAgger session

These calls are stable. Change them only with a note on both PRs.
- `fwd_pulse.search(starts, targets, limit, *, cap_s, initial_U, forced, max_queue, ...) -> Result(program, U, L, tag, stats, trace)` on relaxed value sets.
- `fwd_pulse_alloc.run(puzzle, cap_s, search=...)` allocates to 48 registers and replays.
- Planned:
  - `order=` (U9): `order(S, T, g, candidates) -> scores`.
  - `initial_program=` and `resume=` (U10).
  - Until U10 lands, a caller that seeds `initial_U` must treat "no program and L == initial_U" as proved (the `initial_U` trap).
- Measured label-cost facts for planning: see `docs/plans/fwd_pulse/gate1_analysis.md`, "Proof cost by helpers needed".

## Verification Contract

- **Unit tests:** `python3 -m pytest tests/test_fwd_pulse.py`. Existing suites stay green: `python3 -m pytest tests/test_target_pulse.py tests/test_pulse_u2.py`.
- **Gate 1 (approved and run on PR #9; done).**
  - Run: `scripts/fwd_pulse_gate.py --gate 1`, over the 5,430 tiny cases plus the 66 E certificates, with a 300 s cap each.
  - Pass:
    - 0 disagreements;
    - every E certificate reproduced with L = U = its certified length, or ended capped with L ≤ certified ≤ U;
    - every program replays.
  - Ceiling 66 × 300 s = 5.5 CPU-h. Expected well under 1 CPU-h.
- **Gate 1 rerun on the U8 engine (needs approval; the exact session's first request).** Run all 66 certificates from a frozen export with `--workers 1`, so that one engine covers every certificate. Same pass rule as gate 1.
- **Gate 2 (needs a separate owner approval after gate 1).**
  - Run: `scripts/fwd_pulse_gate.py --gate 2`, on 12 medium parents × 3 arms (KTD11) × 300 s, which is 3.0 CPU-h, about 45 min wall on 4 cores.
  - Pass: P's total replayed writes ≤ B's at both 30 s and 300 s, with 0 invalid outputs.
  - Also reported:
    - wins, ties and losses per parent;
    - totals excluding P's largest paired gain;
    - L and the proof count per arm.

## Review Record (split, 2026-12-18)

- **Advisor review of the split; its corrections are applied:**
  - the h = 4 count corrected (2 of 10 proved, not 2 in 13), and the h = 3 medians corrected (41 s over all 12, 63 s over the 9 slow ones);
  - U9 scoped to the 19 slow certificates, with a 9.5 CPU-h ceiling;
  - ordering headroom marked unverified until it beats a larger `decide` budget (U9, baseline first);
  - the U8 gate 1 rerun request includes the tiny cases, so one engine covers all of gate 1;
  - the queue memory figure marked as an estimate;
  - the handoff checked from a clean export without `data/`;
  - the superseded rerun verdict marked in `gate1_rerun/README.md`.
- **Label design (recorded in the DAgger plans on #11):** "proven negatives" from `_lb_full` exclusions were dropped as unsound, because those exclusions are relative to the incumbent.
- **ce-doc-review:** skipped under the owner's standing "no reviewer agents" rule.

## Definition of Done

- U1–U7 merged on the PR branch, their tests green, existing Pulse suites green.
- No change to solver defaults, `policies.py`, `src/santa/dagger_weights.json`, or any sealed split.
- Dead-end and experimental code removed from the diff.
- Gate runs happen only after approval. Each gate's results, ledger and verdict are committed under `docs/plans/fwd_pulse/` and reported on PR #10 with "[Claude] ".
