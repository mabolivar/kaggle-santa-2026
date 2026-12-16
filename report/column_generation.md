# Column generation (Dantzig–Wolfe by target): prototype and measurement

Date: 2026-12-16. Code: `src/santa/colgen.py`, entry point `improve(puzzle, programs, time_limit) -> program`.
Scratch scripts and raw results: `/tmp/claude-0/s/919499637705/scratchpad/colgen/` (`run.py`, `res20.json`,
`raw8.json`).

## 0. Summary

- On 20 scored puzzles, pool = v12, v11_pr, star_match, mitm_fast, bd_search, v10, v8, vr128, single process:

  | | Total | vs (a′) | Puzzles improved vs (a′) | Seconds per puzzle |
  |---|---:|---:|---:|---:|
  | (a) best input program, as given | 4,286 | | | |
  | (a′) best single program after lift + re-emit (no solver) | 4,273 | | | < 0.1 |
  | (b) recombination only (integer master over seed columns) | 4,273 | **0** | **0** | 4 (median 0.3) |
  | (c) full column generation, 60 s | 4,268 | −5 (−0.12%) | 4 | 62 |

  v12 alone is 4,289 on these puzzles.
- **Recombination of whole target cones gains nothing.** The −13 between (a) and (b) is entirely the lift: on two
  puzzles `star_match.csv` carries 7–10 dead or duplicate instructions (380 → 373, 361 → 351), and the re-emitted
  program beats v12 (378, 359). The integer master then picks that one program.
- **Column generation proper gains 5 instructions on 4 puzzles in 60 s each.** Not worth a full run.
- The restricted-master LP ends at 3,748, 12.2% below (c). This is the LP over the generated columns, **not** a
  lower bound for the puzzles: pricing is heuristic and the column space is restricted. The only bound valid
  for the puzzle that the duals give is Σ_t π_tt = 567, which equals the number of targets.
- **Useful by-product:** lift + re-emit every pool program before taking the per-puzzle minimum. It costs
  milliseconds, and v12 misses it on 2 of 20 puzzles here.

## 1. Formulation

S = starting values, T = targets not in S, V = candidate helper values (grows). K_t = derivation trees of
target t, each grounded in S. Tree k uses the value set U_k ⊆ V \ S; a_vk = 1 if v ∈ U_k.

```
min  Σ_{v ∈ V\S} z_v
s.t. Σ_k λ_tk = 1                  ∀ t            (μ_t)
     Σ_k a_vk λ_tk ≤ z_v           ∀ t, v ∈ V     (π_tv ≥ 0)
     λ ≥ 0, 0 ≤ z ≤ 1
```

- Dual feasibility of z_v gives Σ_t π_tv ≤ 1: π_tv is target t's share of the cost of v.
- **Pricing for t:** minimise Σ_{v ∈ U_k} c_tv − μ_t with c_tv = π_tv for known values and 1 for a new value. That
  is the cheapest derivation of t under dual node weights, where a value used twice in the tree is paid once.
- **No cycle constraints.** Every tree is grounded in S. The union of chosen trees is scheduled by merging them
  one tree at a time, each in its own topological order, first definition wins. Choosing one recipe per value
  independently could cycle (tree A builds v from a, tree B builds a from v); the tree-by-tree merge cannot.
- **Registers are ignored** in the model. `path_relinking.realise` squeezes the merged table into 48 registers,
  and `check_program` verifies the result.
- **The master is pessimistic.** If t1's tree contains another target t2 with one derivation and t2's own column
  uses a different one, the model pays for both; after the merge the closure keeps one. The true length is
  therefore ≤ the master objective. After each decode the cones of the garbage-collected table are added as
  columns, so the model catches up.

Lagrangian bound: for any π ≥ 0 with Σ_t π_tv ≤ 1, z* ≥ Σ_t min_k Σ_v π_tv a_vk, equivalently
z_RMP + Σ_t (minimum reduced cost of t). It is a bound only when the inner minimum is proven; see §4.

## 2. Implementation choices

| Step | Choice |
|---|---|
| Recipe hypergraph H | Values of all valid pool programs (`lift`), all their recipes; plus one-operation relations among the ≤ 1,100 most relevant values (at most 12 per result value); plus 1-new-value recipes (below). |
| Seed columns | For every pool program and target: the target's ancestor cone in that program. Baseline (b) uses exactly these columns. |
| Master LP | HiGHS through `scipy.optimize.linprog`. Rows (t, v) only where a column of t uses v; a missing row has dual 0. Values with identical column incidence are merged into one weighted z (same LP, far fewer rows). Interior point plus crossover was 3 times faster than dual simplex (0.1 s against 0.3 s at 550 columns); the LP is very degenerate. |
| Pricing | Per target, Bellman fixpoint over H of label(v) = c_tv + label(a) + label(b) (Knuth's generalisation of Dijkstra to hypergraphs; numba). The tree is extracted, de-duplicated, and its true reduced cost computed. Costs: π_tv if the row exists, 0 if v has a z column but no row for t, 1 if no column uses v. A second tree is priced with the first tree's values discounted. Tie-break ε·(1 − z_v). |
| New values (rows and columns together) | Pair table P1 of the active values. For each incumbent value v and active a: w = v−a, v+a, a−v, v/a, v·a, a/v looked up in P1 (hash inversion, numpy). Adds w = b∘c and v = a∘w to H; kept: 3 per v with the fewest operands outside the incumbent. New values cost 1 in pricing until a column uses them. Only depth 1 is implemented. |
| Primal columns | For each target: cheapest tree when everything the other targets need is free and all else costs 1 (single-target regrow inside H). |
| Diving | Fix the column with the largest λ, mark its values paid, re-price, repeat. |
| Integer master | CP-SAT, 1 worker, hinted with the incumbent, last 30% of the budget. |
| Decode | Merge as in §1, `closure`, `realise` with the positions of all pool programs, `check_program`. |
| Safety | Invalid inputs are dropped; any exception or unschedulable result returns the best valid input. |

Modes: `mode="seed"` is (b); `mode="graph"` prices over H without new values; `mode="full"` is (c).

## 3. Results

20 scored puzzles, 60 s limit for (c), one process on a machine shared with three other jobs. n = targets to
build. z_RMP = final master LP. Gap = (c − z_RMP) / c. L_H and Σπ_tt are explained in §4.

| Puzzle | n | v12 | (a) best input | (a′) re-emit | (b) seeds only | (c) full CG | z_RMP | Gap | L_H | Σπ_tt | Columns | Seconds (c) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0015 | 30 | 285 | 285 | 285 | 285 | 285 | 278.2 | 2.4% | 58.5 | 30 | 1,043 | 66 |
| 0055 | 16 | 92 | 92 | 92 | 92 | 92 | 76.9 | 16.4% | 30.2 | 16 | 1,416 | 65 |
| 0105 | 30 | 170 | 170 | 170 | 170 | 170 | 148.1 | 12.9% | 50.7 | 30 | 1,286 | 65 |
| 0155 | 31 | 298 | 298 | 298 | 298 | 298 | 284.1 | 4.7% | 57.1 | 31 | 1,040 | 67 |
| 0165 | 28 | 359 | 359 | 351 | **351** | **350** | 272.7 | 22.1% | 60.5 | 28 | 1,054 | 66 |
| 0205 | 31 | 158 | 158 | 158 | 158 | 158 | 135.9 | 14.0% | 61.8 | 31 | 1,606 | 66 |
| 0255 | 32 | 403 | 403 | 403 | 403 | **401** | 401.0 | 0.0% | 67.9 | 32 | 1,113 | 51 |
| 0305 | 31 | 199 | 199 | 199 | 199 | 199 | 171.6 | 13.7% | 57.6 | 31 | 1,593 | 65 |
| 0355 | 29 | 136 | 136 | 136 | 136 | 136 | 118.2 | 13.1% | 50.5 | 29 | 1,825 | 65 |
| 0405 | 31 | 394 | 394 | 394 | 394 | 394 | 330.3 | 16.2% | 69.3 | 31 | 1,043 | 65 |
| 0455 | 7 | 34 | 31 | 31 | 31 | 31 | 30.5 | 1.5% | 16.8 | 7 | 198 | 1 |
| 0505 | 28 | 137 | 137 | 137 | 137 | 137 | 126.1 | 8.0% | 51.6 | 28 | 1,756 | 65 |
| 0555 | 30 | 150 | 150 | 150 | 150 | **149** | 124.9 | 16.2% | 55.8 | 30 | 1,905 | 66 |
| 0605 | 31 | 195 | 195 | 195 | 195 | 195 | 156.3 | 19.9% | 57.4 | 31 | 1,379 | 66 |
| 0655 | 30 | 378 | 378 | 373 | **373** | **373** | 302.3 | 19.0% | 62.8 | 30 | 1,105 | 67 |
| 0705 | 28 | 179 | 179 | 179 | 179 | **178** | 168.2 | 5.5% | 55.8 | 28 | 1,491 | 66 |
| 0755 | 32 | 130 | 130 | 130 | 130 | 130 | 111.9 | 13.9% | 53.6 | 32 | 2,000 | 66 |
| 0805 | 28 | 183 | 183 | 183 | 183 | 183 | 164.3 | 10.2% | 55.8 | 28 | 1,612 | 65 |
| 0905 | 32 | 316 | 316 | 316 | 316 | 316 | 263.4 | 16.6% | 65.6 | 32 | 1,240 | 66 |
| 0955 | 32 | 93 | 93 | 93 | 93 | 93 | 83.5 | 10.2% | 50.6 | 32 | 1,465 | 62 |
| **Total** | 567 | 4,289 | **4,286** | **4,273** | **4,273** | **4,268** | 3,748.4 | 12.2% | 1,089.9 | 567 | | 62 avg |

Readings:

- **(b) equals (a′) on all 20 puzzles.** (a′) is the minimum over the pool of `realise(closure(lift(p)))`. The two
  apparent wins (0165, 0655) are the re-emitted star_match program, not a mixture. The seed master is solved to
  optimality in 0.1–8 s (median 0.3 s), and its LP value equals its integer value on all 20 puzzles: with cone
  columns only, the LP already says "take one program".
- **(c) adds 1–2 instructions on 4 puzzles** (0165, 0255, 0555, 0705), all found by the final CP-SAT solve over the
  generated columns, none by diving. On 16 of 20 puzzles it returns (a′).
- **Registers bite on large puzzles.** In a later 20 s run on 0655 the integer master found 369 (against 373), but
  `realise` could not schedule it in 48 registers in any of the three merge orders, so the incumbent was kept.
- **Code version.** The table was produced before three small changes to `colgen.py`: hints for z in CP-SAT, the
  re-emit of every pool program at start (so `improve` now returns at least (a′)), and removal of a final pricing
  loop that overran the limit by about 5 s. §3.1 ran with the first change only.
- **Time.** (c) uses the whole limit (plus about 5 s in the version measured). The dive completed on
  only 7 of 20 puzzles within 42 s, because each dive needs 60–100 LP solves of 0.1–0.5 s. When it completed, its
  result was never better than the incumbent: equal on the trivial 0455, otherwise 1–8 instructions worse.

### 3.1 Pool without the polished programs

8 of the 20 puzzles, pool = star_match, mitm_fast, bd_search, v8, vr128 (no LNS-polished program), 30 s:

| Puzzle | (a) best input | (b) seeds only = (a′) re-emit | (c) full CG | z_RMP |
|---|---:|---:|---:|---:|
| 0055 | 94 | 94 | **93** | 78.7 |
| 0165 | 359 | 351 | **350** | 277.0 |
| 0205 | 159 | 159 | 159 | 137.8 |
| 0355 | 145 | 145 | 145 | 117.5 |
| 0505 | 144 | 144 | **143** | 127.3 |
| 0655 | 378 | 373 | 373 | 309.2 |
| 0755 | 133 | 133 | 133 | 112.9 |
| 0805 | 196 | 196 | **191** | 169.9 |
| **Total** | 1,608 | 1,595 | 1,587 (−0.5% vs a′) | 1,330.3 |

(c) improves 4 of 8 over (a′) here (−8), against 4 of 20 (−5) with the polished pool: the machinery works, but
what it finds on raw programs the LNS has already found in v12 (0805: 196 → 191 here, v12 has 183). (b) again
equals (a′) on all 8.

## 4. Bounds: what is and is not valid

| Quantity | Total | Valid lower bound for |
|---|---:|---|
| CP-SAT bound of the integer master | ≈ 30–40 per puzzle | the integer master over the generated columns only; useless (1 worker, weak propagation) |
| z_RMP | 3,748 | **nothing rigorous.** It is the LP optimum over the generated columns. It would bound the LP over all trees of H only if pricing were exact; ours is a tree-sum heuristic stopped by a time limit. |
| L_H = Σ_t (max-recursion label of t under π) | 1,090 | the master LP (and integer master) over **all trees of the current H**. The recursion m(v) = π_tv + min over recipes of max(m(a), m(b)) is a proven lower bound on the set cost of any derivation of v in H. Not valid for the puzzle: H is a tiny part of the value universe. |
| Σ_t π_tt | 567 | **the puzzle.** Every tree of t contains t, and a valid dual vector must give values outside the master a total weight ≤ 1 over all targets, so a tree made of new values can cost as little as π_tt. |

- Both L_H and Σπ_tt need Σ_t π_tv ≤ 1. Checked on three puzzles (0055, 0455, 0655): the maximum over v is
  1.000000 to 1e-13, so no dual weight sits on the z ≤ 1 bounds.
- The valid puzzle bound collapses to the number of targets, which is the trivial bound. This matches
  exactness_analysis.md §5.2: no cheap relaxation certifies more than n + small. The LP duals can only charge
  for values the master knows; any tree through unknown values escapes them.
- A stronger valid bound needs **exact pricing over all values**, that is, an exact single-target search with
  dual node weights. The exact level sets reach depth 3 from the pool; targets here need 3–13 helpers each. Not
  available.
- The 12% LP–integer gap is mostly the weakness of the linking rows: with λ = ½ on two trees of every target, each
  z_v is ½. Branching on z_v (or on "v is built / not built") would be the natural rule; CP-SAT with one worker
  does not close it in 20 s.

## 5. Why the gain is small

1. **The inputs are already locally optimal for these moves.** v12 comes out of value-set LNS, which tries the
   same 1-new-value recipes at 10⁴ moves/s with plateau moves and up to 3 new values. The 1-new recipes here found
   nothing a single target could use.
2. **Pools share little.** Programs of different policies share 6–40 helper values (path_relinking.md §3), so a
   target's column from program B drags in B's private hubs. Mixing cones of two programs never paid on 20
   puzzles, the same result as pure path relinking.
3. **Target-level columns are coarse.** A column is a whole cone (60–300 values). Changing one shared helper needs
   new columns for every target above it, which only dual pricing can produce, and the duals of a 12%-fractional
   LP point at mixtures, not at programs.
4. **LP cost.** 0.1–0.5 s per LP in Python limits the run to 100–230 LP solves per minute, so diving is too slow.

A compact recipe-level model (x_v, y_recipe, lazy cycle cuts; idea 6 of public_notebooks.md §3) would address
point 3. Column generation avoids the cycle cuts but pays with coarse columns.

## 6. Link to pulse as the pricing engine

Lozano, Duque and Medaglia (2016, "An exact algorithm for the elementary shortest path problem with resource
constraints", Transportation Science 50(1)) use the pulse algorithm as the pricing engine of a vehicle-routing
column generation: depth-first propagation of partial paths with dual-weighted arc costs, pruned by
(i) bounds from a bounding phase, (ii) infeasibility, (iii) rollback dominance.

The mapping to this pricing problem:

| Pulse (ESPPRC pricing) | Here |
|---|---|
| Path from depot to depot | Derivation tree of target t grounded in S |
| Arc cost c_ij − π_i | Node cost c_tv = π_tv, or 1 for a new value, paid once per distinct value |
| Bounding phase: best reduced cost from each node per resource level | Label of each value: `_labels` in sum mode (heuristic, upper bound) and max mode (valid lower bound inside H) |
| Prune if cost so far + bound ≥ incumbent reduced cost | Same test with the max-mode label; this would make pricing exact **inside H** |
| Resource (capacity, time) | Number of new values allowed (depth 1 here; 3–4 with the MITM level sets) |
| Elementarity | Acyclic derivation (a value never derives itself) |

Two differences matter. First, the cost is over a *set* (a shared sub-expression is paid once), so labels are not
additive and dominance between partial trees is weaker than on paths; this is the same obstacle described in
exactness_analysis.md §4.2. Second, the graph is implicit and unbounded: a pulse over H gives a bound for H
only. The existing P6 per-target pulse (`p6_pulse_target.py`) accepts node weights with small changes and is the
natural replacement for the Bellman heuristic if this line is continued.

## 7. Recommendation

- **Do not run (b) or (c) on all puzzles.** (b) gains nothing beyond re-emission; (c) gains 0.12% for 60 s per
  puzzle (about 17 CPU-hours for 1,000 puzzles, for roughly −200 if the sample is representative). Value-set LNS
  gets far more from the same time.
- **Do run lift + re-emit over every submission in the pool** before the per-puzzle minimum (`lift`, `closure`,
  `realise`; milliseconds per program). On this sample it is worth −13 against v12's inputs, all from star_match
  on two large puzzles. `colgen.improve(puzzle, pool, 2, mode="seed")` does it as a side effect.
- If the line is continued: a register-aware decode (Belady with rebuild instead of rejecting), C++ or `highspy` with warm starts for the LP, a recipe-level master, new values to
  depth 2–3 from the MITM level sets, and branching on z_v.

## 8. Files

- `src/santa/colgen.py`: `improve(puzzle, programs, time_limit=60, stats=None, mode="full")`.
- Requires `scipy` (HiGHS) and `ortools` (CP-SAT); both were installed with pip in this session.
