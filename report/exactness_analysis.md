# Exactness analysis: what can be made exact in the Santa 2026 solver

Date: 2026-12-15. Scope: analysis only; no code under `src/` or `scripts/` was changed.
Scratch scripts and raw outputs: `/tmp/claude-0/s/919499637705/scratchpad/exact/` (`e1.py` … `e9.py`).

How to read the status marks:
- **[measured]**: I ran it in this session; the method is given next to the number.
- **[proved]**: a short argument is given in the text.
- **[paper]**: checked against the PDF in this session (section, page or table cited).
- **[not verified]**: reasoning or recollection only; nothing was run or looked up.

No sub-agents were available in this session (no Agent tool), so all of the work below is my own.
`p5_pulse_order.py` was being edited by another agent; I audited the version on disk at about 19:00 (it already has the `table_K` / `comp_table` options).

---

## 1. Executive summary

**Fully exact is out of reach, except on the 16 tiny puzzles, where we are already optimal.** The reason is not the one in our current view, though, and the difference changes the priorities.

1. **Tiny puzzles are closed.** A breadth-first search over value sets is exact when `value_limit ≤ 48`. It gives 57 instructions for the 16 scored tiny puzzles, and `v4.csv` has exactly 57 on them. **[measured]**
2. **Provable per-puzzle lower bounds stay near the trivial one.** The best cheap rigorous bound I could compute is 29,818 for the scored set, against the trivial 26,898 (+10.9%). **[measured]** I see no relaxation that certifies much more (§5).
3. **A counting argument gives the typical floor for the independent family: about 3.1–3.7 instructions per target.** We spend 12.6 there on the scored set. This is a statement about almost all random instances, not a proof for one puzzle. **[measured, with a stated model]**
4. **The 48 registers do not bind our current programs, but they are the binding resource for the approach that looks most promising.** In `v4.csv` the peak number of simultaneously live values is 22 (median) and 26 (maximum). **[measured]** For programs of that kind the problem is a shortest straight-line program problem over value *sets*, and register allocation can be done afterwards. A method that keeps a pool of operands alive on purpose (items 5 and §6) uses all 48, and the cap is what sets the counting floor.
5. **The arc grammar is the bottleneck, not the search depth or the ordering.** Our programs carry about 3.7 bits of target per instruction on independent puzzles. An instruction that picks two of 48 values can carry up to about 12 bits; the states v2 actually reaches deliver about 8 bits per instruction forwards (|F2| ≈ 1.2·10⁵). **[measured]**
6. **The pulse machinery is applied faithfully in form but not in substance.** The papers get exactness from a cheap exact bound over a fixed graph and explore 10⁵–10⁷ pulses. P5 expands 1–3 queued states and 12–33 children per puzzle in 6 s. **[measured]** At that scale no bound ever fires (`prune_bound` = 0 in all three runs).

**What contradicts the current view.**

| Current view | Finding |
|---|---|
| Lower bounds are weak because multiplication grows too fast | True for *provable* bounds. But a counting bound is strong and shows where the floor is: about 3.1–3.7× on independent, not 1×. |
| Deeper search for one target pays little (P6: −0.9%) | P6 searched deeper inside the same radix grammar. A meet-in-the-middle search over *all* operations is a different oracle. From a fixed mid-run state, a split over stored level sets priced four 40-bit targets at 28 instructions (v2: 44) and four 50-bit targets at 39 (v2: 65). Three of the plans were replayed and verified. It found nothing for 60-bit targets (§3.2.1). |
| Register capacity is a resource to model (ESPPRC analogy) | Not as a feasibility constraint on today's programs: peak liveness is 26 of 48. It matters in a different way: 48 is the size of the operand pool, which caps the information per instruction. |
| Independent puzzles dominate the gap | They are 37% of our scored total (85,928 of 230,777). The other families are 63% (144,792, at 7.2× their bound). Even at the counting floor on independent (about 21,000) our total would be about 166,000, so the leaders' 124k cannot be reached by fixing independent alone. |
| "Exact cost ≤ 3" tables are the next lever | They matter for shared and multiplicative puzzles only. On independent puzzles no chain plan of cost ≤ 5 exists for any target tested (15 of 15), and a cost-6 one for at most 1 of 15. |

**Top experiments** (details in §6): (1) a meet-in-the-middle oracle with stored forward levels F2/F3, a tree split and residual recursion, exact up to level 4 and an upper bound beyond; (2) a value-set transposition table and the sound dominance rule in P5, replacing the unsound remaining-set label; (3) exact window re-optimisation with that oracle; (4) a minimum-cost arborescence over exact pairwise costs for the structured families; (5) per-puzzle rigorous bound reporting, so that we know which puzzles are closed.

---

## 2. The model, stated precisely

A program is a straight-line program (SLP): a sequence of values `v_s = a op b`, where a and b are starting values or earlier results. Three models are used below.

| Model | State | What "exact" means in it |
|---|---|---|
| **M0** (Kaggle) | 48 registers with contents | the true optimum |
| **M1** (set model) | the set of values computed so far, never forgotten | optimum of M0 whenever the M1 optimum has peak liveness ≤ 48 |
| **M2** (target-order model) | set of built targets, plus whatever the plans left behind | best concatenation of single-target plans; a *restriction* of M1 |

**M1 is a relaxation of M0, and in practice equal to it.** Any M0 program is an M1 program of the same length, so opt(M1) ≤ opt(M0). **[proved]** Conversely, an M1 program can be replayed in M0 if at every step at most 48 values are live (still to be read). Live ranges in straight-line code are intervals, so the minimum number of registers for a *fixed* instruction order equals the peak liveness, and a linear scan achieves it. **[proved; standard interval-graph colouring]**

Measured peak liveness of `v4.csv` on the 1,000 scored puzzles (`e8.py`; a value is live from its definition to its last read): median 22, 90th percentile 24, maximum 26. **[measured]** I expect shorter programs to stay well under 48 too, but that is not measured. A pool-based method that deliberately keeps many operands alive (§3.10) is the one case that needs the check.

**Consequence.** The exactness questions below are asked in M1 unless stated otherwise. Two cautions:
- The LRU eviction in `Machine` is an implementation detail that can only hurt (it can evict a value a later plan would have reused).
- M1 lets a plan read *any* earlier value, so its operand pool is unbounded. In M0 the pool is at most 48 values. For a pool-based method (§3.2.1, §6 experiments 1 and 6) "exact in M1" is therefore only a lower bound for M0, and which 48 values to keep becomes part of the problem. The experiments in §3.2 respect this: they use the 48 register values as operands, not every value computed so far.

---

## 3. Component-by-component analysis

### 3.1 (a) Feasibility oracle: `verify.check_program`

- **Does:** replays the Kaggle rules. **Exact: yes.** Four Kaggle submissions agreed with it.
- **Improve:** nothing. One caution: Python integers do not overflow, but `p3_backward_budget` uses `int64` arrays; products are guarded there (`v <= limit // a`), and every table witness is re-checked by `replay`.

### 3.2 (b) Single-target cost oracle: Planner beam and BudgetTable

**What it does now.**
- `Planner`: beam of 3 over radix steps `t = a·q + r`, `a·(q+1) − s`, `a ± d`, halving and +1. Returns an upper bound.
- `BudgetTable`: exact cost for levels 0–3, level 4 inside a restricted set of shapes.

**Is level 3 really exact? Yes.** A 3-instruction program in which every instruction is needed has last step `v = x op y`, with x, y drawn from S and the two earlier results i1, i2. The cases are: i2 built from i1 and combined with an S value (chain); `i2 op i2` (self-op); `i2 op i1` with i2 independent of i1 (P×P); `i2 op i1` with i2 built from i1 (diamond). There is no fifth case. **[proved by case analysis]** `_brute_force_check(8)` passed in this session. **[measured]**

**Level 4 is not exact.** Shapes missing from `_level4`: (P×P) op s, (diamond) op s, (self-op of a level-2 value) op s, and the sharing shapes `y op x` where y is a 2- or 3-step value built from x. So `lb(v, admissible=True)` correctly caps at 4.

**How to make it exact to level 4, and useful to level 7.** The key observation is that a *split* `v = x op y` with x in a stored set X and y in a stored set Y costs |X| lookups, not |X|·|Y|: iterate over x and look up the inverse (`v − x`, `v + x`, `x − v`, `v / x`, `v · x`, `x / v`) in Y.

| Level | Shapes to add | Work per value at \|S\| = 48 | Status |
|---|---|---|---|
| 4 exact | for each u ∈ B1(v) (about 100–290 values): is u ∈ P×P (iterate P, look up in P), diamond, self-op; plus F2-diamonds | about 4·10⁶ lookups | feasible in numpy (0.2–1 s), trivial in C |
| 5 heuristic | F2 op F2 (iterate F2, look up in F2); B1(v) meet (P op F2) | 7·10⁵ to 4·10⁶ lookups | numpy |
| 6–7 heuristic | F3 op F2, F3 op F3, with F3 stored sorted | 6·\|F3\| lookups, \|F3\| = 5–12·10⁶ measured | numpy prototype measured: 22–39 s to build F3 for one state, 0.5–1.3 s per query. Needs incremental maintenance or C to run every round |

Exactness beyond 4 needs every shared-subexpression shape, whose number grows quickly; I would stop claiming exactness at 4 and call levels 5–7 "upper bounds from a complete tree-split search".

**Experiment 1: chain search from a real mid-run state** (`e6.py`). **[measured]**
- Method: run v2, stop when half the targets are covered, take the 48 register values as S. For five remaining targets per puzzle, build the backward chain sets B1–B3 (S operands, all six inverse operations) and intersect them with P and F2. Levels 6 and 7 were estimated by sampling 10⁵ elements of B3 (in practice nearly all of B3).
- Puzzles: practice_0005 (40-bit limit), 0008 (50-bit), 0018 (60-bit), all independent.

| Quantity | Idealised count | Measured |
|---|---:|---:|
| \|F1\| (one-step values) | 2·48² ≈ 4,600 | 2,517–2,769 |
| \|F2\| | ≈ 10⁶ | 1.15–1.6·10⁵ |
| \|B3(t)\| | (6·48)³ ≈ 2.4·10⁷ | 1.2–1.7·10⁵ |
| chain plan of cost ≤ 5 | — | 0 of 15 targets |
| chain plans of cost 6 | — | about 1 for one 38.6-bit target, 0 for the other 14 |
| v2 cost for the same targets | — | 9–12 (40-bit), 14–18 (50-bit), 14–21 (60-bit) |

Reading: backward sets are small because additions commute (B3 is about C(96,3), not 96³) and because multiplication and exact division rarely apply to a 40–60-bit value. So chains are a poor shape for these targets, and exact tables to level 4 or 5 will not move the independent family.

**Experiment 2: tree split with F3** (`e9.py`). **[measured]** See the results table in §3.2.1 below.

**Expected impact.** A numpy level-4-exact table mostly helps shared and multiplicative puzzles; I estimate 1–2% on top of P3. The tree-split oracle is the candidate for independent puzzles; mixed puzzles are untested (§3.2.1).

#### 3.2.1 Tree-split results

**Method** (`e9.py`). Same mid-run states as Experiment 1. F3 was built as (F2 op S) ∪ (P op P); the diamond and self-op shapes were left out, so the F3 used is a subset of the true one. For each target t, iterate x over one stored set and look up `t − x`, `t + x` and `t / x` in the other. A hit in F_i op F_j is a valid plan of cost at most i + j + 1 (the two halves need not share anything). **[measured]**

| Puzzle (limit) | \|F3\| | Build time (numpy) | Query time per target | Targets with a plan ≤ 7 | Costs found | v2 cost, same targets |
|---|---:|---:|---:|---:|---|---|
| practice_0005 (40-bit) | 5.1·10⁶ | 22 s | 0.5 s | **4 of 5** | 6, 7, 7, 7 | 10, 12, 10, 9 (and 12 for the miss) |
| practice_0008 (50-bit) | 6.4·10⁶ | 28 s | 0.9 s | 0 of 5 | none | 14–18 |
| practice_0018 (60-bit) | 9.8·10⁶ | 39 s | 1.3 s | 0 of 5 | none | 14–21 |

Witness counts for the 40-bit puzzle: F2 op F2 (cost 5): 0 for all five targets; F3 op F2 (cost 6): 5 plans, all for one target; F3 op F3 (cost 7): 10–40 plans for each of four targets.

**Witness check** (`e10.py`). For three of the 40-bit targets I took one hit pair (x, y), asked `BudgetTable(S, L, K=3).cost` for the exact cost and witness of each half, and replayed both witnesses with `replay`. All three check out: exact costs (2, 3), (3, 3), (3, 3), giving verified plans of 6, 7 and 7 instructions. **[measured]** The plans were not spliced into a full program.

**Residual recursion** (`e10.py`). For targets with no direct split: take the 16 values of F3 nearest to t, and for each solve the residual |t − x| with the same level sets and one split (cost limit 6). Total cost = 3 + 1 + cost(residual). These totals come from set membership; the witnesses were not replayed. **[measured]**

| Puzzle | Bits of t | Gap to nearest F3 value (bits) | Best total found | v2 cost |
|---|---|---|---|---|
| practice_0005 (independent) | 38.6–39.4 | 16–21 | 8, 8, 8, 8 (direct split is better where it exists: 6, 7, 7) | 10, 12, 10, 12 |
| practice_0008 (independent) | 48.0–49.0 | 29–32 | **9, 10, 10, 10** | 16, 18, 14, 17 |
| practice_0018 (independent) | 58.6–59.4 | 38–44 | none with one recursion level | 18, 16, 17, 21 |
| practice_0002 (mixed) | 56.9–58.9 | 39–42 | none with one recursion level | 13, 16, 19, 18 |

**Reading.**
- On the 40-bit puzzle the best plans cost 6, 7, 7, 8 against v2's 10, 12, 10, 12: 28 instead of 44 instructions (−36%).
- On the 50-bit puzzle they cost 9, 10, 10, 10 against 16, 18, 14, 17: 39 instead of 65 (−40%).
- This is a direct counter-example to "per-target search pays little". The gain comes from a plan shape the radix grammar cannot express: two large operands, each a 2- or 3-step value.
- The direct-split hit rate follows the counting estimate |F3|² / range: 2⁴⁴·⁶ / 2⁴⁰ ≫ 1 for the 40-bit puzzle, 2⁴⁵·² / 2⁵⁰ ≈ 0.04 for the 50-bit one, 2⁴⁶·⁴ / 2⁶⁰ ≈ 10⁻⁴ for the 60-bit one.
- F3 is sparser near a large target than a uniform spread would give: the nearest value is 29–32 bits away for a 49-bit target, so one recursion step removes about 18 bits, not log₂|F3| ≈ 23.
- 60-bit targets leave a 38–44-bit residual, which one split does not solve at cost ≤ 6. They need a second recursion level; the predicted total is 12–13 against v2's 16–21. **[not verified]** The same holds for the one mixed puzzle tried, so the benefit for mixed puzzles is untested.
- The states used here are whatever v2 left in the registers. A pool chosen on purpose (§6, experiment 6) should do better. **[not verified]**

**Scope of the measured result.** Of the 6,809 scored independent targets, 40.9% are at most 42 bits, 33% are between 42 and 52 bits, and 26.3% are above 52 bits. **[measured]** The two bands with measurements (−36% and −40%, four targets each, one puzzle each) cover about three quarters of them.

**Projected effect** (estimate, not measured). If the two measured bands generalise and the top band gains nothing, the scored independent group would drop by roughly 25–30% (about 21,000–26,000 of its 85,928 instructions, 9–11% of our total). The sample is 8 targets on 2 puzzles, priced from one fixed state each, with no full program built; treat the figure as an order of magnitude.

### 3.3 (c) Lower bounds

**What exists:** `|remaining|`, and "≥ 4" from the exact level-3 table for a single target.

**Rigorous bounds computed here** (`e7.py`). **[measured]**

| Bound | Argument | Practice (200) | Scored (1,000) |
|---|---|---:|---:|
| Trivial n | one new target per instruction | 5,288 | 26,898 |
| Growth: n + d − 1 | the largest value at most squares per step, so the smallest target needs d steps; the first target appears at step ≥ d, then at most one per step | 5,610 | 28,562 |
| Growth + exact BFS to depth 3 from the starts | if no program of ≤ 3 instructions produces any target, the first target appears at step ≥ 4 | 5,843 | **29,818** |

That is +10.9% over the trivial bound, and still 7.7 times below our score.

**Why per-target exact costs do not add up to a bound.** The exact cost of each target from the current state is a lower bound for *that* target only. Summing over targets is invalid, because one intermediate can serve many targets. This is the same reason the papers' bounds are valid only because costs are additive along a path.

**A support bound (rigorous, small).** Call a target *supported* if it is one operation away from two values in A = starts ∪ other targets. An unsupported target needs a non-target operand, which costs at least one extra instruction. Measured on practice (`e3.py`): 97.7–100% of targets in every non-tiny family are more than 2 steps from A, so they are unsupported. **[measured]** This proves LB ≥ n + 1 on essentially every puzzle, which the growth bound already gives. Sharpening it to "how many intermediates are needed" is a hitting-set problem in which I intermediates can serve about I + I(I−1) targets generically, giving roughly n + 6 for n = 27. **[not verified; not implemented]**

**The counting bound (typical-case, strong).**
- Claim: in M0, a program of length L starting from k values produces at most Π over steps of (2m² + 1)·e outcomes, where m = min(48, k + i) is the number of defined registers and e = 48 once the registers are full (choice of destination), else 1.
- Why 2m² + 1: `+` and `×` are symmetric (m(m+1)/2 results each); `−` needs a > b and `÷` needs a ≥ b (m(m−1)/2 each, plus the value 1). Writing to an empty register while one is free loses nothing.
- A program of length L covers at most C(L + k, n) different target sets of size n.
- A program shorter than L can be padded to length L with instructions that recompute an existing value, so N(L) also counts all shorter programs.
- So the number of instances solvable in ≤ L steps is at most N(L)·C(L + k, n). If targets are drawn uniformly from a range of size R, all but a fraction 2⁻¹⁰ of instances need L with log₂N(L) + log₂C(L + k, n) ≥ log₂C(R, n) − 10.

Result for the 45 independent practice puzzles (`e2.py`): 4,779 instructions with R = value_limit (3.66 per target), 4,055 with R = observed target span (3.10 per target). **[measured]** The targets are not uniform on [1, limit] (the decile histogram of t/limit is skewed low), so the 3.10 figure is the safer one. For shared, multiplicative and mixed puzzles the targets are planted with structure and the uniform model says nothing.

**Can it be made a per-puzzle certificate? No.** It bounds how many instances are easy, not which. Certifying "this puzzle needs ≥ L" means excluding every program shorter than L, and I know of no relaxation that does so cheaply (§5).

### 3.4 (d) Primal bound

- **Does:** v2 is the incumbent; every policy returns something no longer than it.
- **Exact?** Not applicable; an incumbent only needs to be valid.
- **Improve:** start P5 from the best program of *any* policy (the `base` argument exists). With no pruning bound that ever fires, the incumbent's only role today is the "never worse" guarantee.

### 3.5 (e) Path completion

- **Does:** `complete_from` runs cheapest-next from a clone, updates the incumbent, never prunes.
- **Sound?** Yes. [WCR14] §3.2 prunes only when the *minimum-cost* completion is feasible; a heuristic completion is their "minimum-weight" case, which may update the bound but not prune. **[paper]** Our use matches that case exactly.
- **Can it prune?** Only with a completion that is provably optimal from the state. That holds in one situation: every remaining target is one step away (cost n_rem, equal to the lower bound). The `forced` rule already covers it.
- **Improve:** completion is where P5 spends its time (7–19 completions in 6 s). A faster completion (lazy repricing, already present as an option) gives more states per second; it does not give exactness.

### 3.6 (f) Target-ordering search (P5)

| Element | Sound? | Comment |
|---|---|---|
| State = cloned Machine | yes | carries more than needed (registers); the value set suffices in M1 |
| Arcs = top-3 targets by Planner price | **no** | a beam; the optimum may need the 4th |
| Bound g + \|remaining\| ≥ UB | yes, admissible | never fired in three 6-second runs (`prune_bound` = 0) |
| Label on the remaining-target set | **no** | two prefixes with the same remaining set can hold different intermediates; the pruned one may be better |
| `forced` (take every 1-step target now) | **yes in M1** | proved below |
| Queue by ψ = g + completion | heuristic order | affects speed only, never correctness |

**`forced` is a valid dominance rule in M1.** Let t be one instruction away from the current value set, and let Q be any optimal completion. Q must produce t at some step j. Move that instruction to the front: the program `[t = a op b] + Q without step j` has the same length, and every later read still finds its operand, because in M1 values are never lost. **[proved]** In M0 it also holds whenever a register is free or holds a dead value at that moment, which the liveness numbers say is always the case in practice.

**A sound label.** State A dominates state B if g(A) ≤ g(B) and values(A) ⊇ values(B). Then remaining(A) ⊆ remaining(B), and any completion of B runs from A. **[proved in M1]** Two usable forms:
- *Transposition table:* key = frozenset of values; prune on equal key and g no better. This catches reorderings of independent instructions. Cost: one hash per state.
- *Superset dominance:* compare against a few stored states. Rarely triggers; not worth it.

The current label is strictly more aggressive than either and can cut the optimum. Its saving grace is that so few states are explored that it rarely matters either way (`prune_rollback` = 0–4 per run).

**Can M2 be solved exactly?** Only in simplified forms.
- If plans left nothing behind (state = starts ∪ built targets), M2 is a shortest Hamiltonian path with set-dependent arc costs. Held–Karp needs 2ⁿ·n oracle calls; n = 27 gives 3.6·10⁹ exact-cost calls. Not feasible.
- If the cost of t depends on the starts plus *one* earlier target, the best structure is a minimum-cost arborescence rooted at the starts, which Edmonds' algorithm finds in polynomial time. This is exact relative to that sub-model and needs only n² oracle calls on small operand sets (§6, experiment 4). **[not verified experimentally]**
- With two parents it is a minimum directed hypertree, NP-hard in general but small enough for a MIP at n = 27 (about 9,500 hyperarcs). **[not verified]**

M2 itself is a restriction: the true optimum interleaves plans and deliberately builds shared non-targets, so "exact in M2" is not "optimal".

### 3.7 (g) Per-target search (P6)

- **Does:** depth-first search over the Planner's decompositions with a budget `ub`, a fail-memo keyed on (n, ub), and bound pruning with levels 0–3.
- **Exact?** Exact *inside the grammar* only if the node budget is not exhausted; the grammar excludes most programs (§3.9).
- **Why it gained little (−0.9%):** the grammar's plans are already near the grammar's optimum; raising the beam budget from 100 to 1,000 gave −2.3% (REPORT §5). The loss is in the grammar.
- **Make it exact:** replace it with the level-set oracle of §3.2. IDA* over single-target plans is the same computation organised depth-first; without stored forward sets it repeats work, so meet-in-the-middle is the better organisation here.

### 3.8 (h) Bounding phase and budget levels (P3)

- **Does:** rebuilds an exact-cost table for the current S each round, probes levels 0, 1, 2, 3, 4 in increasing order, and builds the cheapest target.
- **Sound?** As *pricing*, yes: levels ≤ 3 are exact single-target costs.
- **As a bound?** Only for one target at a time. "No remaining target costs ≤ 3" proves the *next* target costs ≥ 4, hence a state bound of g + 4 + (n_rem − 1) instead of g + n_rem. That is admissible and three instructions tighter, but it is all the table can give, because of sharing (§3.3).
- **The user's backward-budget idea:** see the audit in §4. Short version: in [ESP16] the bound table is computed once per column-generation subproblem and is valid for every pulse, because the graph is fixed. Here S changes after every instruction, so the table is a per-state oracle rather than a reusable bound matrix.
- **Improve:** incremental update. Adding one value v to S adds about 4·|S| values to F1 and about 6·10⁴ to F2, so F2 can be maintained rather than rebuilt (`F2Cache` does the additions; removal is unnecessary in M1, since nothing needs to be evicted).

### 3.9 (j) The restricted arc grammar

This is the component that costs the most.

**Information per instruction** (`e8.py` extension, scored set, `v4.csv`). **[measured]**

| Group | Puzzles | Trivial bound | v4 | Ratio | Mean bits per target | Target bits per instruction |
|---|---:|---:|---:|---:|---:|---:|
| Independent (max start > 40) | 242 | 6,809 | 85,928 | 12.62 | 46.7 | 3.7 |
| Other non-tiny | 742 | 20,048 | 144,792 | 7.22 | 33.8 | 4.7 |
| Tiny | 16 | 41 | 57 | 1.39 | 2.5 | — |

(The independent family is identifiable in the scored set: in practice, all 45 independent puzzles and no others have a starting value above 40.)

- A radix step `t = a·q + r` spends 2 instructions to remove log₂a bits. With a from a pool of small values this is 4–5 bits per instruction at best, which is what we measure.
- The ceiling is log₂(2·48²) ≈ 12.2 bits per instruction; real v2 states reach about 8.4 forwards (log₂|F2| / 2).
- **Is the grammar complete?** No. It contains no step whose two operands are both freshly computed large values other than `a·q` with a ∈ S, no division steps inside the recursive search, and no reuse across targets except through S.
- **Can a restricted grammar be optimal?** For addition chains the analogous restriction (star chains, where each step uses the previous result) is known to be suboptimal for some targets. **[not verified; recalled from the addition-chain literature, Hansen 1959]** So exactness needs the full operation set, as in §3.2.

### 3.10 (i) Hubs and register capacity

- **P4 does:** scores candidate non-target values that lie in several targets' backward sets, plus gcds, differences and quotients of target pairs.
- **Exact?** No; it is a greedy set-cover heuristic with heuristic gains.
- **Capacity:** not binding for v4-style programs (§2). It is the binding resource for a deliberate *pool* strategy: keep up to about 40 well-chosen values alive so that F2 and F3 are as large as possible. Liveness then approaches 48 by design, and allocation must be explicit.
- **How much hidden sharing is visible?** Census on the practice set **[measured]**: the share of targets whose gcd with another target exceeds max(1000, largest start²) is 17.7% (shared), 14.0% (multiplicative), 5.2% (mixed), 0% (independent). The share with another target within 0.1% is 18.9% (shared), 7.2% (mixed), 3.1% (multiplicative), 3.4% (independent). So gcd and difference hubs can reach a fifth to a third of the targets in shared puzzles and far fewer elsewhere. The rest of the planted structure is not visible to these two tests.
- **Exact hub selection** is the Steiner version of the arborescence in §3.6: candidates are the hubs, terminals are the targets. It can be written as a MIP for one puzzle (27 terminals, a few hundred candidates). The answer is exact relative to the candidate list and the pairwise cost oracle, not to M1. **[not verified]**

### 3.11 (k) Whole-program search space and symmetry

- **Size in M1:** the i-th instruction has at most 2(k+i)² + 1 outcomes. For L = 100 the product is beyond any search.
- **Canonical forms that are safe (each loses no optimal program):**
  1. No instruction recomputes a value already present. **[proved in M1: delete it]**
  2. No dead instruction: every result is a target or is read later. **[proved]**
  3. Commuting instructions in a fixed order: if step i+1 does not read the result of step i, require result(i) < result(i+1). This removes up to L! reorderings. **[proved: adjacent independent instructions can be swapped]**
  4. `forced` (§3.6).
- **Exact search with these rules** is what solves tiny puzzles. It scales with the number of distinct value sets, which is bounded by 2^limit; `value_limit ≤ 48` is fine, 10⁶ is not.
- **Scored-set census** (`e1.py`): 16 puzzles have limit ≤ 48; 32 have limit ≤ 10⁶; 116 have limit < 2²⁸. **[measured]** The mid group has 7–13 targets each; they are the natural test bed for exact ideas, though not solvable exactly by set BFS.

### 3.12 (l) Other exact formulations considered

| Idea | Verdict | Reason |
|---|---|---|
| DP over subsets of targets | no | the state must include the intermediates; without them it is Held–Karp with 2²⁷·27 exact-oracle calls |
| Column generation / set cover | no valid bound | columns are program fragments; the LP bound is valid only if pricing is exact over *all* fragments, which is the original problem. With a restricted column set it is a heuristic |
| MIP / CP-SAT on the whole program | tiny and small only | 60-bit products of two *variables*; bit-blasting one multiplier is about 3,600 partial products, and the instance contains factoring as a sub-question. Realistic for L up to about 8 **[not verified]** |
| IDA* with pattern databases | no | see §5.3: a homomorphic abstraction small enough to tabulate cannot certify more than a few levels |
| A* with a magnitude heuristic | weak | the heuristic is the growth bound, about log₂log t |
| Meet in the middle | **yes** | §3.2; the one technique that changes what is computable |
| Number-theoretic structure | partial | factorisations of the structured families show planted cofactors, not smooth numbers (`e4.py`); shared puzzles have clusters of targets a few hundred apart. Useful for hub candidates, not for exactness |
| Exact register allocation | yes, trivial | interval colouring after the fact (§2) |

---

## 4. Paper fidelity audit

All three PDFs were opened in this session; citations are to what I read. Pages read: [CSP13] all 7 pages; [ESP16] pp. 349–356 (not p. 348 or p. 357); [WCR14] PDF pages 4–12 (Algorithms 1–2, §3, §4, Tables 1–4, Fig. 1). I did not read [WCR14] pages 1–3 or 13 onwards, so the claims in `pulse_strategies.md` about its Table 5 ("best promise about 8×") and §6 ("at most 23% on plain CSP") remain unchecked.

### 4.1 What the papers do, and at what scale

| Paper | Problem | Source of exactness | Instance size | Runtime |
|---|---|---|---|---|
| [CSP13] | constrained shortest path, 1 resource | two backward Dijkstra runs give an admissible resource bound (§3.2) and cost bound (§3.3); complete DFS otherwise | up to 40,000 nodes, 800,000 arcs (§4.1) | 0.01–0.55 s (Table 1, p.381) |
| [WCR14] | weight-constrained shortest path with replenishment | preprocessing bounds; path completion with the *min-cost* path; DFS to depth δ then queue | road networks up to 6,262,104 nodes, 15,248,146 arcs (Table 3) | pulse < 0.01–11.66 s after 2.3–64 s preprocessing (Table 3) |
| [ESP16] | elementary shortest path with capacity and time windows | bounding matrix r(v, τ) from pulses run backwards in the time budget (§4.2, Alg. 3); rollback (§4.3); no dominance labels (p.350) | Solomon 100-customer instances | 0.02–1.12 s per subproblem (Table 4); 0.30 s geometric mean, of which 0.22 s bounding (Table 5) |

Checked details: Q = 3 labels (best cost, best resource, one random) in [CSP13] §4 p.380; Δ = 10 and lower limit 0.2·t̄ in [ESP16] p.353; lookup rounds down to the nearest computed level (the 85 → 80 example, p.352); bounds ignore capacity (p.351); "cannot apply bidirectional search" (p.351); δ = 2 in [WCR14] §4.3; path completion −9.2% and queueing −65.8% (Table 4). `pulse_strategies.md` §1 reports all of these correctly. **[paper]**

One omission there: [WCR14] Algorithm 2 line 8 does keep dominance, with a list of non-dominated paths per node. Only [ESP16] drops it.

Scale of our search, for comparison (`p5_pulse_order.solve`, 6 s, three practice puzzles): 1–3 queue pops, 12–33 children, 7–19 completions, 0 bound prunes, 0–4 label prunes. **[measured]** [ESP16] Table 5 reports thousands to millions of pruned paths per 0.3 s subproblem. We are four to six orders of magnitude below the regime in which pulse pruning does its work.

### 4.2 Is the mapping faithful?

| Paper concept | Our mapping | Faithful? |
|---|---|---|
| Fixed graph, additive arc costs | implicit graph; arc cost depends on the whole prefix | **no**. Additivity is what makes a backward bound valid for every prefix. |
| Elementarity (visit each node at most once) | each target built once | superficially. In ESPPRC elementarity is a *constraint* that makes the problem hard (negative cycles). Here every target *must* be visited and costs are positive, so it is a Hamiltonian-path structure, closer to a TSP with state-dependent costs than to ESPPRC. |
| Resource (time, capacity) with a hard limit | instruction budget = incumbent − spent; registers | the budget is the objective, not a second resource. Registers do not bind today's programs (§2). So the searches we run now have effectively **no resource constraint**, so infeasibility pruning, the second strongest rule by paths pruned in [ESP16] Table 5, has no counterpart. |
| Bounding phase: one matrix r(v, τ), reused by all pulses | BudgetTable rebuilt for every state | **different role.** In the paper it is a bound used for pruning; ours is an exact oracle used for pricing. Solving the most constrained level first is preserved, and is the right order for the same reason (the tight levels are cheap). |
| Round-down lookup | `gt[v] ≥ b` | faithful, for single-target budgets |
| Path completion prunes when min-cost completion is feasible | completion never prunes | correct and necessary (§3.5) |
| Rollback: compare P ∪ {v_k} ∪ {v_j} with the path that skips v_k | label on the remaining-target set | **not faithful and not sound.** Rollback is valid in the paper because the shorter path dominates in every resource (time, load, visited set). Ours compares two orders that leave different register contents. The sound analogue is the value-set dominance of §3.6. |
| Dominance, Q = 3 labels, incomplete but safe | one label per remaining set | the paper's labels may fail to prune but never prune the optimum (p.379). Ours is the opposite: it may prune the optimum. |
| Queueing δ = 2, best promise | same | faithful as an exploration order; ψ is an estimate here, a bound there |
| Complete arc set | top-3 children | a beam; removes exactness by itself |

### 4.3 What an exact pulse on our problem would require

1. **A complete arc set.** Either one instruction per arc (M1, about 2m² arcs per state) or, in M2, all targets as children with an exact plan each.
2. **An admissible completion bound that is close to the truth.** We have g + n_rem, improvable to g + n_rem + 3 when the table shows no target within 3. The papers' bounds are tight enough to prune almost everything; ours leaves a factor of 4–8 between bound and incumbent.
3. **Sound dominance.** Value-set transposition and `forced`.
4. **Enough pulses.** Even with 1–3, the tree in M1 has depth about 100 and branching in the thousands.

With (2) as weak as it is, an exact pulse terminates only where plain BFS already does: the tiny puzzles. This is the precise sense in which the pulse papers do not transfer: their contribution is the bound, and we do not have one.

### 4.4 Where the pulse ideas *are* correctly leveraged

- Incumbent from a heuristic plus "never worse" (the papers' primal bound).
- Solving tightly budgeted problems first (P3 levels; P6's `ub − 1` loop). This is the genuinely transferable idea from [ESP16], and the meet-in-the-middle oracle of §3.2 is its natural extension: level tables F1, F2, F3 are the bounding matrix for a *fixed* S.
- Depth-limited DFS with a best-promise queue as an anytime ordering heuristic.

---

## 5. Impossibility and limits

### 5.1 Complexity (by analogy)

- Computing a shortest addition *sequence* for a set of integers is NP-complete (Downey, Leong and Sethi 1981). **[not verified in this session; cited from memory]** That result is for addition only and for unbounded n. It does not formally cover four operations with n ≈ 27 and a value limit, so it is an indication, not a proof for our problem.
- With multiplication, the length of the shortest program for a single integer is the τ-complexity of Shub and Smale, for which no efficient algorithm or good lower-bound technique is known. **[not verified]**

### 5.2 No cheap relaxation certifies more than n + small

- **Dropping targets:** the cost of a subset is a lower bound, but exact costs are only computable to level 3–4 for one target, far below the true 100+.
- **Per-target sums:** invalid because of sharing (§3.3).
- **Growth:** gives log₂log, about 2–4 instructions per puzzle.
- **Counting:** strong (3.1–3.7× on independent) but only in aggregate.
- **LP over fragments:** valid only with exact pricing (§3.12).

So the certified gap will stay near 7× even if our solutions become optimal. We can know the typical floor; we cannot prove a specific puzzle is closed, apart from tiny ones.

### 5.3 Why pattern databases do not help

A pattern database needs an abstraction φ with φ(a op b) determined by φ(a), φ(b), so that abstract distances are admissible. For integers under +, −, × the natural choice is reduction modulo a prime p (division by a multiple of p must be treated as "any residue", which keeps it admissible). In the abstract space, one step from 48 residues reaches up to 2·48² ≈ 4,600 residues, so every residue is within k steps as soon as 4,600^k ≳ p. To certify "cost > k" the modulus must exceed about 2^(12k), and tabulating exact abstract distances at that size costs as much as the concrete search. **[heuristic counting argument; not proved, not tested]** Magnitude is the only thing that makes large targets expensive, and a small homomorphic image discards it.

### 5.4 Why chain-shaped plans are a dead end for independent targets

Measured in §3.2: |B3| ≈ 1.3·10⁵ and |F2| ≈ 1.2·10⁵ at |S| = 48. A chain plan of cost j + 2 exists with probability about |B_j|·|F2| / range. For a 40-bit target that reaches 1 only at j ≈ 4–5 (cost 6–7), and each extra 8–10 bits of target costs roughly one more level. Observed: about one cost-6 plan among five 39-bit targets, none for 48- and 59-bit targets. **[measured]**

### 5.5 What the 48-register limit does and does not limit

It does not constrain our programs (peak 26). It does cap the information per instruction at about 12.2 bits, which is where the 3.1–3.7× floor comes from. With unboundedly many registers the floor would keep falling as the pool grew.

---

## 6. Exactness roadmap and experiment plan

### 6.1 What can be exact, and relative to what

| Item | Exact relative to | Status |
|---|---|---|
| Tiny puzzles (limit ≤ 48) | M0 | done: BFS confirms `v4` is optimal on all 16 |
| Single-target cost ≤ 3 from a value set | M1 | done (BudgetTable) |
| Single-target cost ≤ 4 | M1 | add four shape families (§3.2); S effort |
| Register allocation | M0, for a fixed order | trivial; not needed at peak 26 |
| `forced`, value-set transposition, canonical order | M1 | proved sound; transposition not implemented |
| Parent structure over targets | arborescence sub-model | Edmonds; not implemented |
| Window re-optimisation | M1, for windows whose exports are ≤ 2 values and whose optimum is ≤ 4 | needs the level-4 table |
| Per-puzzle lower bound | M0 | n + growth + BFS-3: 29,818 on the scored set |
| Whole puzzle, non-tiny | — | not achievable; no bound to terminate on |

### 6.2 Prioritised experiments

Every gain below is an estimate unless it is marked measured.

| # | Experiment | Expected gain | Effort | Risk | Helps independent / mixed? |
|---|---|---|---|---|---|
| 1 | **Tree-split oracle with residual recursion.** For the current 48 values keep sorted F1, F2, F3 (incremental: a new value adds about 6·10⁴ entries to F2). For a target, test F_i op F_j for i + j ≤ 6, cheapest first; if nothing is found, recurse on the residual to the nearest F3 values. Use it for pricing in v2/P5 and as P6's replacement. First step: a numpy prototype on 5 independent practice puzzles that emits and verifies full programs. | measured per-target: 28 instead of 44 instructions (40-bit puzzle), 39 instead of 65 (50-bit puzzle); nothing found for 60-bit targets. Projection: 21,000–26,000 on the scored set (9–11%), **not verified** | L (C or Cython; numpy prototype first) | F3 memory (10⁷–10⁸ values); plans that share nothing across targets | independent: yes, the main lever. Mixed: untested (one 60-bit mixed puzzle gave no plan) |
| 2 | **Sound dominance in P5.** Replace the remaining-set label by a value-set transposition table; keep `forced`; add the "+3 if no target within 3" bound. | 0–1%; mainly correctness, and it makes later exact claims legitimate | S | none | neutral |
| 3 | **Exact window re-optimisation.** For each instruction window with one or two exported values, ask the level-≤4 oracle (later the tree-split oracle) for a shorter program from the values live at the window start. Accept only verified, shorter programs. | 1–3% on structured families; grows with oracle depth | M | splice bugs; `check_program` guards | a little, once #1 exists |
| 4 | **Arborescence over exact pair costs.** c(t ∣ starts ∪ {u}) by exact search on the small operand set (k + 1 ≤ 9 values; forward sets are tiny there), then Edmonds. Extend with hub candidates (gcd, differences, quotients) as Steiner nodes in a MIP. | unknown; aimed at shared, multiplicative, mixed (144,792 instructions today) | M | pair costs may all be high (97.7–100% of targets are > 2 steps from starts ∪ other targets); visible hubs cover only 14–18% of targets by gcd and 3–19% by proximity (§3.10) | no for independent; possibly mixed |
| 5 | **Bound and gap report.** Emit per puzzle: trivial, growth, BFS-3 bound, and for independent puzzles the counting floor. | no score gain; tells us where effort is wasted (tiny: closed) | S | none | diagnostic |
| 6 | **Pool design for independent puzzles.** Choose 30–40 pool values to maximise the spread of F2/F3 over the target range, rather than whatever the previous plans left. | potentially large, on top of #1 | L | speculative | yes |
| 7 | **Exact level 4 in numpy** (the missing shapes). | about 1% on shared and multiplicative | S | none | no |

### 6.3 What will not help the independent and mixed families

- Exact tables to level 4 or 5 (no plans exist that cheaply; §5.4).
- Better target ordering (P5), hubs from backward-set intersections (P4), tie-breaking (P3): independent targets share nothing that these can find. 100% of independent targets are more than 2 steps from starts ∪ all other targets.
- More beam or node budget inside the radix grammar (P6; REPORT §5).
- Register-aware modelling.

What can help them: a different plan shape with two large operands (experiment 1), and a better pool (experiment 6).

### 6.4 A note on time budget

Kaggle scores a CSV, so the 2–8 s per puzzle is our own choice. At 60 s per puzzle on 4 cores the whole set takes about 4 hours. Experiment 1 should be costed against that, not against the current budget.

---

## 7. Experiments run in this session

| Script | What it measures | Result |
|---|---|---|
| `e1.py` | exact optimum by BFS over value sets, puzzles with limit ≤ 48 | practice: exact 50, v2 51 (v2 non-optimal on practice_0175: 5 vs 4); scored: exact 57 = v2 = v4 |
| `e2.py` | counting bound, 2⁻¹⁰ exception rate | independent practice: 3.10–3.66 per target |
| `e3.py` | exact cost (1, 2, or ≥ 3) of each target from starts ∪ all other targets | ≥ 3 for 100% independent, 99.7% mixed, 97.7% multiplicative, 98.5% shared |
| `e4.py` | factorisations and near-pairs, two puzzles per family | structured families show clusters and planted cofactors; independent shows none |
| `e5.py` | chain search from the starting values only, cost ≤ 6 | no plan for any independent target (expected: too few operands) |
| `e6.py` | chain meet-in-the-middle from a 48-value mid-run state | §3.2 table |
| `e7.py` | rigorous bounds | scored 26,898 → 28,562 → 29,818 |
| `e8.py` | liveness and bits per instruction in `v4.csv` | peak live 22 / 24 / 26; 88.3% of instructions produce non-targets |
| `e9.py` | tree split with F3 | §3.2.1 |
| `e10.py` | witness replay for three split plans; residual recursion; one mixed puzzle | §3.2.1 |
| inline script | pairwise gcd and near-pair census of targets, practice set | §3.10 |
| P3 `_brute_force_check(8)` | level ≤ 3 exactness | passed |
| P5 with stats, 6 s, 3 puzzles | search volume | §4.1 |

All experiments are single-process and small: three independent puzzles and five targets each for `e6`/`e9`. The hit rates are indicative, not population estimates.

---

## 8. References

- **[CSP13]** L. Lozano, A. L. Medaglia. On an exact method for the constrained shortest path problem. *Computers & Operations Research* 40 (2013) 378–384.
- **[WCR14]** M. A. Bolívar, L. Lozano, A. L. Medaglia. Acceleration strategies for the weight constrained shortest path problem with replenishment. *Optimization Letters* (2014).
- **[ESP16]** L. Lozano, D. Duque, A. L. Medaglia. An exact algorithm for the elementary shortest path problem with resource constraints. *Transportation Science* 50(1) (2016) 348–357.
- P. Downey, B. Leong, R. Sethi. Computing sequences with addition chains. *SIAM J. Computing* 10 (1981). **[not verified in this session]**
- M. Shub, S. Smale. On the intractability of Hilbert's Nullstellensatz and an algebraic version of "NP ≠ P?". *Duke Math. J.* 81 (1995), for τ-complexity. **[not verified]**
- J. Edmonds. Optimum branchings. *J. Res. Nat. Bur. Standards* 71B (1967). **[not verified]**
- W. Hansen. Zum Scholz–Brauerschen Problem. *J. reine angew. Math.* 202 (1959), for the suboptimality of star chains. **[not verified]**
- Repository documents: `report/REPORT.md`, `report/algorithms.md`, `report/pulse_strategies.md`.
