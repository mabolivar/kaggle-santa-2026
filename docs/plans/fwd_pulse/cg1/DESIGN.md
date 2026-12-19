# CG-1: independent formulation, hub-piece column generation

**Status:** design only, requested by owner comment 7872640509. No implementation, runs, scored access, deployment or submission. The compute window closed at 14:52 UTC; this document was written afterwards and touches no code.

**Independence.** I did not look for the owner's other formulation. This design is grounded in the #10 code and in the repo's earlier column-generation prototype (`src/santa/colgen.py`, measured in `report/column_generation.md`). That prototype gained −0.12% on 20 scored puzzles. Section 0 says what this model changes relative to it.

## 0. Why a different column

`colgen.py` uses one column per target: the whole derivation cone of the target (60–300 values). Report §5 gives four reasons it gained little:

1. **Coarse columns.** Changing one shared helper needs new columns for every target above it.
2. **Weak linking.** Rows Σ a_vk λ_tk ≤ z_v on every cone value give fractional ½–½ mixtures, a 12% LP–IP gap.
3. **Non-additive pricing.** A value shared inside a cone should be paid once, but the Bellman hyperpath pays it per use. Pricing was a heuristic tree-sum.
4. **Registers ignored.** An integer solution of 369 on scored 0655 could not be scheduled in 48 registers.

**CG-1 cuts columns at shared values.** Sharing is an explicit master variable, so the column cost is exactly additive given the leaves. A column is small, typically 1–6 writes, which is the scale the #10 backward Pulse already builds. Points 2–4 are handled in sections 2 and 3, or flagged where they are not.

## 1. Model

**Data.**
- S: starting values. T: targets not in S.
- **Hubs H:** values outside S that the master may build once and share. Every target is also an owner, and owners are O = T ∪ H.
- Value limit L. Legal recipes are v = a ∘ b with ∘ ∈ {+, −, ×, /}, v positive, division exact, and v ≤ L, as in `verify.check_program`.

**Column.** A column k of owner u ∈ O is a **piece**:
- P_k: a set of private values, with u ∈ P_k and P_k ∩ S = ∅. Each value in P_k has one legal recipe.
- Every operand of those recipes lies in P_k ∪ S ∪ L_k.
- L_k ⊆ O ∖ {u} are the leaf owners the piece uses. The recipe graph over P_k is acyclic.
- **Cost:** c_k = |P_k|, the number of writes. Private sharing inside a piece is counted once.
- **Incidence:** a_hk = 1 if h ∈ L_k.

**What a column guarantees.**
- **Replayability:** given registers holding S and the leaves L_k, its writes replay legally in any topological order and produce u.
- **No register guarantee:** a column says nothing about how many registers it needs, or about anything outside itself.

**Variables.**
- λ_k ≥ 0 for each column.
- y_h ∈ [0, 1] means hub h is built. y_t = 1 for every target t.

**Master LP (restricted to the generated columns).** Dual variables are in brackets.

```
min   Σ_u Σ_{k∈K_u} c_k λ_k
s.t.  Σ_{k∈K_t} λ_k            = 1        t ∈ T                       [μ_t free]
      Σ_{k∈K_h} λ_k − y_h      = 0        h ∈ H∖T                     [μ_h free]
      y_h − Σ_{k∈K_u} a_hk λ_k ≥ 0        (u,h): some column of u uses h  [π_uh ≥ 0]
      −y_h                     ≥ −1       h ∈ H∖T                     [ρ_h ≥ 0]
      −Σ_{(u,h)∈C} Σ_{k∈K_u: a_hk=1} λ_k ≥ −(|C|−1)   lazy cycle cuts C   [σ_C ≥ 0]
      λ ≥ 0, y ≥ 0
```

- **Linking rows** are disaggregated per pair (u, h). This is the stronger form; one row per h would allow more fractional sharing.
- **Leaf targets:** a linking row (u, t) with y_t = 1 is redundant, so π_ut = 0. Using another target as a leaf is free in pricing, which is correct because the target must be built anyway.
- **Cycle cuts:** without them, the LP and the integer master could choose u uses h while h uses u. The cuts are separated by a DFS on the support graph of (u → h) with Σλ > 0.

**Dual.**

```
max   Σ_{t∈T} μ_t − Σ_h ρ_h − Σ_C (|C|−1) σ_C
s.t.  μ_u − Σ_{h∈L_k} π_uh − Σ_{C∋(u,h), h∈L_k} σ_C  ≤ c_k     every column k of owner u
      Σ_u π_uh ≤ μ_h + ρ_h                                     every hub h ∈ H∖T (from y_h)
      π, ρ, σ ≥ 0
```

- **Interpretation:** μ_u is the marginal cost of providing owner u. π_uh is the share of hub h's cost that user u pays. The y_h row says users together pay at most what the hub costs to provide.

**Reduced cost of a column k of owner u:**

```
c̄_k = |P_k| − μ_u + Σ_{h∈L_k} π̂_uh,     π̂_uh = π_uh + Σ_{C ∋ (u,h)} σ_C
```

- **Additivity:** given its leaves, the cost is exactly additive. Each private value costs 1, and each distinct leaf costs π̂ once, however often it is used.
- **New pairs:** if a pair (u, h) has no row yet, its row is slack when created (y_h ≥ 0 = current use), so π_uh = 0 is a valid dual extension. Pricing with π = 0 for new pairs is therefore exact for the current owner set O.
- **New hubs:** a value outside O cannot be a leaf. Pricing must build it privately, at cost 1.

**Hub generation (row and column generation, heuristic outer loop).** A value enters H with y_h, one column (its cheapest piece) and no linking rows. Sources:
1. a value that is private in two or more columns with λ > 0, so it is paid twice;
2. values of the incumbent and the input program with two or more distinct consumers;
3. the forward closure of S ∪ O with at most 2 helpers (`early_join.forward_probe`);
4. GenB square and target-sum values (`recipes_b`).

|O| is capped at |T| + 64. This outer loop is not exact; see section 3.3.

**Initialization (makes the incumbent representable):**
1. `path_relinking.lift(incumbent)` gives defs and closure.
2. Hubs = targets ∪ the values with two or more distinct consumers. Every other value has one consumer, so each owner's piece is its maximal private sub-DAG down to hubs and starts.
3. These pieces form a feasible integer master solution whose cost is the closure size, which is at most the replayed writes. So the master is never worse than the re-emitted incumbent.
4. Add one cheapest piece per owner from the #10 constructor.

**Integer recovery.** Price-and-branch: solve the root by column generation, then an integer master over the generated columns.
- **Solver:** CP-SAT with 1 worker, which is deterministic, hinted with the incumbent's decomposition.
- **Variables:** x_k ∈ {0,1}; y_h ∈ {0,1}; Σ_{k∈K_u} x_k = y_u; x_k ≤ y_h for h ∈ L_k.
- **Acyclicity:** integer potentials ℓ_u ∈ [0, |O|], with x_k ⇒ ℓ_u ≥ ℓ_h + 1 for every h ∈ L_k.
- **Objective:** min Σ c_k x_k.
- **Decode:**
  1. Emit the pieces in ℓ order.
  2. Collapse duplicate private values, keeping the first definition. The earliest piece's operands all precede it, so no cycle can appear.
  3. Schedule with `path_relinking.realise(puzzle, defs, pos_list)`, then `check_program`.
  4. If `realise` returns None or a longer program, keep the incumbent.
- **Reported per ID:** model writes, replayed writes, and whether `realise` failed.

**Branching (only if price-and-branch is not enough; not part of the test):**
- **On y_h:** y_h = 0 removes h from the leaf set of every pricing problem and forbids h's columns. y_h = 1 adds y_h ≥ 1, whose dual raises μ_h.
- **On a pair "u uses h":** w_uh = Σ_{k∈K_u} a_hk λ_k ∈ {0, 1}. Pricing for u either forbids leaf h, or requires it and pays the branching-row dual as a constant.
- **Compatibility:** both rules keep pricing a weighted piece search with modified leaf costs or leaf sets.

**Resource rows.** None beyond the cycle cuts. Register pressure is not modelled; section 3.2 explains why and what the decode does about it.

## 2. Pricing oracle and what Pulse provides

**Problem for owner u.** Find a piece rooted at u minimising |P| + Σ_{h∈L} π̂_uh − μ_u. Starts are free; each owner h ≠ u is either a leaf at π̂_uh or derived privately.

**Search state.** This is the backward demand-set Pulse of `target_pulse.py`:
- Node(D, g, steps): D holds the outstanding private values, g the writes plus leaf prices paid so far.
- An arc picks v ∈ D and a recipe v = a ∘ b, at cost +1.
- Each operand is handled one of three ways: if it is in S, nothing; if it is in O ∖ {u}, either a leaf (pay π̂ once) or added to D; otherwise it is added to D.
- A node with D empty is a complete piece.

**What Pulse adds:**
1. **Bound prune.** Each outstanding private value needs its own write, so LB(D) = |D|. Prune when g + |D| − μ_u ≥ the best reduced cost so far, initialised to −ε. This is the same "|D| > b is impossible" cut as `exact_search`.
2. **Memo and dominance** on clean failures per (D, remaining budget). `target_pulse.SubsetIndex` already enforces the safe direction only.
3. **Joins.** An exact forward join (U2, `helper_pulse.decide`) closes a branch when D can be produced from S ∪ leaves with ≤ j helpers. Early join probes cost 12 ms in #10.
4. **Many columns per call.** Every complete piece with c̄ < −ε is kept (up to 5 per owner per round), not only the best.

**Changes needed. None of these hooks exists today; I found no dual hook in the code:**
- `exact_search(starts, goals, limit, cap)` charges every arc 1 and treats starts as free. It needs a per-value leaf weight for owners and a "leaf or derive" branch for operands in O.
- `Gen` takes S from `p.starting_values` and would need S ∪ O as its pool. Leaf prices would enter its score.
- `decide()` would need priced extra starts, or a filter on its witnesses.

**Three pricing domains, and what each proves:**

| Mode | Recipe universe | Status |
|---|---|---|
| Exact | every legal recipe over 1..L (`all_recipes`) | complete, but O(L) per demand: tiny limits only |
| Restricted-exact | v = a ∘ b with a ∈ W = S ∪ O ∪ D ∪ input-program values; b determined; depth ≤ d, \|D\| ≤ cap | exact relative to R_W |
| Heuristic | `Gen` / `GenB` top-K (the #10 A and C constructors) | proves nothing ("misses prove nothing", per `Gen`'s docstring) |

**What termination proves, precisely:**
- **Restricted-exact or exact pricing.** If every owner's pricing finishes within its limits with min c̄ ≥ −ε, the restricted master LP equals, within ε·|O|, the LP optimum of the full master over (O, R). That is a lower bound for the integer master over (O, R) only.
- **Lagrangian bound.** Before termination, z_RMP + Σ_{u∈T} min(0, c̄*_u) + Σ_{h∈H∖T} min(0, c̄*_h) is valid for that same LP, provided each c̄*_u comes from an exact call.
- **Heuristic pricing.** It proves only that the oracle found nothing.
- **For the puzzle itself:** nothing beyond the trivial count of targets. As in `report/column_generation.md` §4, any piece made of values outside O and R escapes the duals.
- **For integer optimality:** nothing beyond CP-SAT's gap over the generated columns.

## 3. Hand-worked example: two targets sharing a helper

S = {2, 3}, T = {36, 14}, L = 100. All values are positive, divisions exact and values ≤ L.

**Private costs, checked by hand:**
- **36 costs 2:** 6 = 2·3, then 36 = 6·6.
- **14 costs 3:** one write from {2, 3} gives {1, 4, 5, 6, 9}. No second write from {2, 3, x} gives 14, and one 3-write route is 6 = 2·3, 12 = 6·2, 14 = 12 + 2.
- **12 costs 2:** 6 = 2·3, 12 = 6·2.

**Optimum is 4 writes.** No 3-write program exists: 36 needs x = 6 as its only one-write helper, and 14 is not one write from {2, 3, 6}; building 36 first does not help either. A 4-write program is 6, 12, 36 = 12·3, 14 = 12 + 2, using hub 12.

**Columns,** with owners O = {36, 14, 12}:

| Column | Owner | Pieces | Leaves | c |
|---|---|---|---|---|
| H | 12 | 6 = 2·3, 12 = 6·2 | none | 2 |
| a | 36 | 36 = 12·3 | {12} | 1 |
| a′ | 36 | 6 = 2·3, 36 = 6·6 | none | 2 |
| b | 14 | 14 = 12 + 2 | {12} | 1 |
| b′ | 14 | 6, 12, 14, all private | none | 3 |

**Primal.** With hub level θ, the cost is 2θ + (θ + 2(1−θ)) + (θ + 3(1−θ)) = 5 − θ, so θ = 1 and the LP equals 4, an integer solution. The LP needs no cycle cuts and ρ = 0.

**Dual.** Maximise μ₃₆ + μ₁₄ subject to:
- π₃₆,₁₂ + π₁₄,₁₂ ≤ μ₁₂, with μ₁₂ ≤ 2 from column H;
- μ₃₆ − π₃₆,₁₂ ≤ 1 (column a) and μ₃₆ ≤ 2 (a′);
- μ₁₄ − π₁₄,₁₂ ≤ 1 (column b) and μ₁₄ ≤ 3 (b′).

The optimum is μ₃₆ = 2, μ₁₄ = 2, μ₁₂ = 2, π₃₆,₁₂ = π₁₄,₁₂ = 1, with value 4. **Each target pays 1, half of the hub's 2 writes.**

**Reduced costs:**
- a: 1 − 2 + 1 = 0, and b: 1 − 2 + 1 = 0;
- a′: 2 − 2 = 0;
- b′: 3 − 2 = 1;
- H: 2 − μ₁₂ = 0.

**Pricing check for 14.** The cheapest piece using leaf 12 has c̄ = 0. A piece through 6, which is not an owner, must build 6 privately: 6, 12, 14 cost 3, so c̄ = 1. So no improving column exists. If 6 were proposed as a hub, with column {6 = 2·3} at cost 1, an alternative optimum appears: hub 6, 36 = 6·6, then 12 and 14 privately for 14. That is 1 + 1 + 2 = 4, a tie.

**When sharing is charged once.** Only when the shared value is an owner and every user takes it as a leaf. If a′ (which builds 6 privately) were chosen together with hub column H (which also builds 6), the model would pay for 6 twice. The decode would collapse the duplicate, so replayed ≤ model. Hub generation source 1 then promotes 6 so the model catches up.

### 3.1 What happens if a register is overwritten

`check_program` discards a target once it has been produced, so targets need not persist. Overwriting a dead register costs nothing, because a write is a write.

Registers: r0 = 2, r1 = 3. The 4-write program

`[×,0,1,2]` → 6, then `[×,2,0,2]` → 12 (overwrites the dead 6), then `[×,2,1,3]` → 36, then `[+,2,0,2]` → 14 (overwrites 12 after its last use)

replays at 4 writes, equal to the model.

If 36 is instead written into r2 (`[×,2,1,2]`), hub 12 is destroyed before its second use. 6 is also gone, so 14 needs 6 and 12 again: 6 physical writes against 4 in the model.

**The model does not handle this. Only the decode does:**
- `realise` picks the order and allocation, and fails when the width exceeds 48.
- No recomputation is attempted. A failed decode keeps the incumbent, and the per-ID report shows model writes against replayed writes.
- The model assumes every hub stays live from its write to its last use. This holds whenever a 48-register schedule of the chosen DAG exists.

### 3.2 Counterexamples to this approach

1. **A helper no single owner wants (the Steiner chicken-and-egg).**
   - **Setup:** w costs 3 writes. Each of t₁, t₂, t₃ is one write from w, and each has a private alternative of 3.
   - **Why pricing misses it:** with w outside O, a piece through w costs 4 > 3, so its c̄ = 4 − μ_i = 1 > 0 at μ_i = 3, and it is never generated.
   - **What is lost:** the optimum, 3 + 3 = 6, against 9 without w.
   - **Consequence:** only the heuristic hub generation can introduce w, and termination does not certify its absence. This is the main structural weakness.
2. **Registers.** A master optimum that cannot be scheduled in 48 registers is lost at decode. This happened for real in the earlier prototype (scored 0655: 369 found, unschedulable, 373 kept).
3. **Fractional sharing.** Two owners with ½–½ mixtures of pieces that use different hubs give y = ½ on both hubs. The disaggregated rows do not remove this. Price-and-branch relies on CP-SAT to close the gap; the earlier prototype's integer gap was 12%.

## 4. Smallest fair practice test (proposal only; needs separate approval)

**Data:** the 12 gate 2 practice IDs, the same panel as the three-arm, LNS and modC screens.
- **Archived outcomes:** the C/modA/modC LNS outcomes and the per-ID minimum, 454.
- **Sealed sets:** untouched. No scored data.
- **Alternatives:** the other 14 allowlisted IDs are tiny (B ≤ 6), so they cannot discriminate. No larger eligible cohort exists (U14 manifest).

**Arms.** All arms start from the same archived 30 s A program and replay it. Each new arm gets a 270 CPU-s whole-worker cap that includes setup, replay and decode, with no tolerance. Harness: `fwd_pulse_gate.run_jobs` via an `lns_screen`-style runner.

| Arm | Content |
|---|---|
| ctrl | unchanged `value_lns`, seed 1: archived, 461 |
| CG-dual | CG-1 with LP duals: restricted-exact pricing first, heuristic Gen/GenB pricing as fallback; hub generation; CP-SAT for the last 30% of the budget; decode via `realise` |
| CG-flat | same oracle, hub sources, column cap per round, integer master and decode, but flat weights (π̂ = 0 and μ_u = cheapest known private cost). Columns are ranked by raw cost, with no LP. This isolates dual guidance. |

That is 24 new jobs, at most 6,480 CPU-s, about 27 min with 4 workers.

**Reusable components:**
- `target_pulse` (Node, Gen, `exact_search`, SubsetIndex);
- `recipes_b.GenB`;
- `early_join.forward_probe`;
- `helper_pulse.decide`;
- `bd_mitm.complete`;
- `path_relinking` (lift, closure, realise);
- `colgen.py`: HiGHS LP wrapper, CP-SAT master and decode skeleton;
- `verify.check_program`;
- the `fwd_pulse_gate` worker harness.

**Dependencies:** free and installed: highspy 1.16.1, scipy 1.18.1, ortools 9.15 (CP-SAT) and numba 0.68.1.

**Stop criterion, fixed before any run:**
- **Continue the CG line** only if all of these hold:
  - CG-dual totals below ctrl (461);
  - it still does after excluding its largest per-ID win;
  - it beats CG-flat.
- **Report regardless:** unique incremental savings against the 454 minimum, Σ max(0, min(ctrl, C, modA, modC) − CG-dual).
- **Stop at once, with no retries:** on any replay failure, budget breach, duplicate or input mismatch.
- **No tuning between arms.** Seeds and parameters are frozen in a manifest before launch.

**Assumptions that could make a negative result misleading:**
- **Pricing universe.** If restricted-exact pricing rarely finishes within the budget, the run tests Gen/GenB's candidate set, not column generation.
- **Python LP time.** The earlier prototype needed 0.1–0.5 s per LP, about 100–230 solves a minute. 270 s may stop far from LP convergence, so the run should report pricing rounds and the final Lagrangian gap.
- **Decode losses.** A master win lost in `realise` is a register or decode failure, not a formulation failure. Report model writes and replayed writes separately.
- **Hub generation.** The heuristic hub sources dominate what CG can find (section 3.2, counterexample 1).
- **Comparator strength.** `value_lns` is strong and wall-clock based, at 545 → 461 from the same inputs. CG may be complementary rather than better, so unique savings matter as much as the head-to-head result.
- **Panel exposure.** The 12-ID panel has been used in four screens, so any result is screen-level evidence only, and there is no clean confirmation cohort.
