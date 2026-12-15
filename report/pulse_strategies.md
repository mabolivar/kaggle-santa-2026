# Pulse-inspired solver strategies for Santa 2026

Based on the full texts of the three papers, not the abstracts. Citations: **[CSP13]** Lozano & Medaglia, C&OR 40(1):378-384; **[WCR14]** Bolívar, Lozano & Medaglia, Optim. Lett. (the PDF has no page numbers, so sections are cited); **[ESP16]** Lozano, Duque & Medaglia, Transp. Sci. 50(1):348-357 (the file is named "2026", but the paper is from 2016).

## 1. What the papers actually do

**Recursion.** `pulse(v, c, t, P)` is a depth-first recursion over outgoing arcs. It carries the partial path, its cost and its resource consumption. When it reaches the end node it updates the incumbent and stops ([CSP13] Alg. 1-2, p.379; [ESP16] Alg. 1-2, p.350). Everything else is pruning.

**Pruning in [CSP13] (§3, pp.379-380).** The check order is dominance, then feasibility, then bounds.
- *Infeasibility:* one backward one-to-all shortest path on the reversed graph gives the minimum resource to the sink, `t(v)`. Prune if `t(P) + t(v) > T` (§3.2).
- *Bounds:* a second backward shortest path gives the minimum cost to the sink, `c(v)`, ignoring the resource. Prune if `c(P) + c(v) >= c̄` (§3.3).
- *Dominance:* each node keeps only Q = 3 labels: the best cost seen, the best resource seen, and one replaced at random (§3.1, §4). This is deliberately incomplete. Dominated paths may slip through, but the optimum is never pruned.
- The incumbent comes only from pulses that reach the sink.

**[ESP16] changes three things.**
- It drops dominance and labels entirely (p.350) and states that bidirectional search does not apply (p.351).
- It adds *rollback* (§4.3, p.352). When the path `P_si ∪ {v_k} ∪ {v_j}` reaches `v_j`, it is compared with the same path skipping `v_k`. If the shorter path is no worse in cost and time, the pulse is pruned. This is pure arithmetic: nothing is stored, and no ancestors are pruned.
- It replaces the backward-Dijkstra bounds with the **bounding phase** (§4.2, Alg. 3, pp.351-352).

**The bounding phase, precisely.** "Backwards" refers to the resource axis, not the graph.
- For τ = t̄−Δ, t̄−2Δ, …, down to t̲, and for every node `v_i`, a forward pulse is run from `v_i` with consumed time preset to τ. Its optimum is stored as `r(v_i, τ)`, or ∞ if infeasible.
- The most constrained problems (almost no time left) are solved first and are trivial. Each looser level is pruned using the levels already stored.
- Lookup rounds down: a path arriving with 85 units consumed uses the bound for 80 (p.352). The prune test is `r(P) + r(v_i, t(P)) >= r̄`.
- The bounds ignore capacity (p.351). Parameters are Δ = 10 and t̲ = 0.2·t̄ (p.353).
- Table 5 (p.356): bounding takes most of the runtime (0.22 s of 0.30 s) and prunes the most paths.

**[WCR14] acceleration strategies (§2-3).**
- *Primal and dual bounds* come from the preprocessing of Smith et al.: min-cost and min-weight paths to and from every node (§2).
- *Path completion* (§3.2): append the min-cost path to the sink. If the completed path is feasible and better, update the incumbent and prune the pulse, because nothing beginning with that prefix can do better. Otherwise try the min-weight completion, which can update the incumbent but does not prune.
- *Pulse queueing* (§3.3): the DFS runs only to depth δ. The pulse is then paused into a queue Q, and the main loop pops pulses until Q is empty (Alg. 1). δ = 1 is breadth-first and δ = ∞ is pure DFS. The best values were δ = 2 (δ = 3 for CSP).
- *Best promise* (§3.4): the queue is ordered by `ψ(P) = c(P) + c(min-cost completion)`.
- *Measured effects:* path completion −9.2% time, queueing −65.8% (Table 4); best promise about 8× over min-cost order (Table 5); at most 23% on plain CSP (§6).

**Corrections to `pulse_algorithm_review.md`.**
- Rollback is the local two-node check above, not ancestor pruning.
- [ESP16] uses no dominance. [CSP13] dominance uses 3 labels, not buckets.
- Queueing is a depth-limit pause. Best promise is its queue discipline, not a separate search.
- [ESP16] bounds are computed by the pulse itself per resource level, not by Dijkstra.
- No paper seeds the incumbent with a Lagrangian or greedy heuristic. [WCR14] takes its initial primal bound from preprocessing; [CSP13] and [ESP16] start without one.

## 2. Mapping to the Santa problem

| Pulse concept | Santa |
|---|---|
| Node | Target level: the set of built targets (bitmask). Instruction level: a sub-goal value v to be made from S. |
| Arc | "Build target t next from the current registers", or one decomposition step `v ← a op b`. |
| Cost | Instructions emitted. Path-dependent: `cost(t | S)`. |
| Path | An elementary order over targets (each visited once, as in ESPPRC), plus the plans. |
| End node | All targets covered. Per target: the sub-goal lands in S (cost 0). |
| Resource | Instruction budget (incumbent − spent), and the 48 registers. |
| Backward bounding | A table `C_k[v]`: exact cost of v from S if ≤ k, else "> k", filled for k = 0, 1, 2, … |
| Path completion | The greedy solver (v1/v2) run from a cloned `Machine`. |

**Where the analogy breaks.**
- The node set is infinite and the arcs are implicit, so "bounds for every node" must be restricted to a finite universe of sub-goals generated backwards from the targets.
- Costs are not additive along a path, because intermediates are shared (`tree_cost` counts shared nodes once), and the bounds go stale whenever S changes.
- Truly admissible bounds are weak: one instruction per remaining target, plus the exact levels 0-3 below.
- In a replay of v2 on a third of the practice set, at least one puzzle in every non-tiny family ended with all 48 registers holding distinct values, so LRU eviction really does delete "nodes".
- The pruning below is therefore mostly heuristic. Safety comes from the incumbent and the portfolio, not from the bounds.

## 3. The backward budget idea, worked out

**Principle borrowed from [ESP16].** Solve the most budget-constrained problems first, store the results per budget level, and reuse them to prune the looser ones. With Δ = 1 instruction, the levels are k = 0, 1, 2, …, K.

**Level tables for the current register set S (n = |S| ≤ 48).**
- `F0 = S`. `F1 = Planner.P` (about 2n², at most ~4,600 values; already built).
- **k ≤ 2 is exact for any program.** Cost 0 means v ∈ S, cost 1 means v ∈ P, and cost 2 means `two_step(v)` succeeds (O(n)). Two instructions admit no other shape.
- **k = 3 can be made exact for any program**, but all four shapes must be tested: a chain (a one-step predecessor of v is two-step); a self-op on a two-step value (`y+y`, `y·y`); `x op y` with x, y ∈ P; and the diamond `y op x`, where y is itself built from x ∈ P (e.g. `(x+x)+x`). The diamond dominates: about 50 lookups per x ∈ P, so about 2·10⁵ set operations per value (roughly 0.1 s in Python). Omit any shape and level 3 is only grammar-restricted.
- **k ≥ 4 is grammar-restricted.** Backward predecessor sets: `B1(v) = {v−a, v+a, a−v, v/a, v·a, a/v : a ∈ S}`, filtered for positivity, exactness and `value_limit`, plus the radix arcs `(q, r)` and `(q+1, s)` already in `_search`. `B_j = B1(B_{j−1})`. The value v has chain cost ≤ j+i if `B_j(v) ∩ F_i ≠ ∅` (meet in the middle).
- Sizes: |B1| ≤ 6n ≈ 290 and |B2| ≤ ~8·10⁴. B3 is out of reach in Python. So the practical table is K = 4 or 5: B2 against F2, tested lazily with `two_step`, or with `numpy.intersect1d` on an int64 array of F2.
- "> K" is a lower bound only inside the grammar. Say so in the code comments.

**Data structure.** `BudgetTable(S, limit, K)` holds `cost: dict[int, int]` (exact where known), `gt: dict[int, int]` ("v costs more than k", the analogue of the ∞ entries), and a witness node per solved value. Lookup rounds down exactly as in the paper: with b instructions left, v is pruned if `gt[v] >= b`.

**Plugging into `Planner._search`.** New signature: `_search(n, depth, ub)`.
1. If `table.lb(n) >= ub`, return failure. Do not write it to `memo` as a cost. Store it as `fail[n] = max(fail[n], ub)`, otherwise a failure under a tight bound poisons later calls. The current memo is keyed on n only.
2. Candidates are ordered by best promise: arc cost plus the sum of `table.lb(child)`. The current inadmissible `h` is only a tie-break.
3. Children get budgets: for `mul`, `ub_q = ub − 2 − lb(r)`, then `ub_r = ub − 2 − c_q`.
4. The initial `ub` is the plan the current beam returns. The search is then re-run with `ub − 1`, a tightly constrained problem that is cheap for the same reason as the paper's first levels.

**Cost.** Levels ≤ 2 for 30 targets cost a few thousand lookups per round. Level 3 costs about 6·10⁶ per round, which is too slow to redo every round (about 10⁸ per puzzle). So compute level 3 lazily, only when no remaining target has price ≤ 2, and update incrementally: adding a value only lowers costs, and after an eviction only the entries whose witness used the evicted value are recomputed.

**Measured caveats (practice set, this session).**
- v2 takes 0.7-1.7 s per puzzle.
- The instructions spent per target have a median near 13 on independent, 4 on multiplicative, and a spread of 3-14 on shared.
- A backward chain search of depth 4 from the starting values, meeting a forward set of depth 2, hit 0 of 30 independent targets (3 puzzles). Pure Python visited roughly 0.4-0.6 million backward nodes per second, and a depth-4 search took 25k-800k nodes per target depending on the operand set (18 vs 45 operands).
- The same run on shared, mixed and multiplicative puzzles was not completed, so P3's gains there are unmeasured.
- So the table certifies and finds only cheap targets (cost ≤ 4-5). It will not shorten a 14-instruction independent target. Its value lies in exact pricing for the ordering decision and in finding values that several targets share.

## 4. Five policies

All are `Puzzle -> Program`. Shared new helpers:
- `Machine.clone()` and `greedy_from(machine)` (the v1 loop started from an existing machine; today `solve` takes a Puzzle).
- An internal deadline. `scripts/solve.py` kills a policy by SIGALRM at 20 s and discards its output, so a policy must stop on its own and return its incumbent.
- `base(puzzle)`: `min(v1, v2)`, cached at module level by puzzle id. `_work` runs all policies for a puzzle in one process, so the roughly 2 s is paid once. A policy returns `base` unless it has something strictly shorter, which makes it never worse than the current portfolio by construction. The portfolio's verify-and-keep-shortest step is a second net. The same cache holds the best program so far, which P7 reads.

**Time budget.** 30-60 min on 4 cores is 7-14 core-seconds per puzzle in total, not per policy. Either give each new policy about 2 s, or run one policy per pass with a larger deadline (about 6 s) and merge with `--keep-best`.

Expected gains are estimates, not measurements.

### P3 `p3_backward_budget` (backward bounding; effort M)
- **Borrows:** the [ESP16] bounding phase, and [CSP13] bound pruning.
- **Idea:** v2's ordering, with the 300-node beam prices replaced by the level table.
```
m = Machine(p)
while m.remaining and time left:
    tab = BudgetTable(m.values, limit, K=4)      # incremental update
    for t in remaining: price[t] = tab.cost(t)   # exact if <= K
    if min(price) <= K: t = argmin (tie: enables most others, see below)
    else: t, plan = v2 pricing with _search(ub=...) pruned by tab
    emit plan (the witness from tab, or the pulse plan)
```
- **Tie-break:** among equal-price targets, prefer the one whose value appears in the most `B1 ∪ B2` sets of the other targets. This is a one-step best-promise rule.
- **Gain:** shared and multiplicative 3-8%, mixed 2-4%, independent about 0%.
- **Risk:** Python cost of the tables. Mitigate with numpy or by lowering K to 3.

### P4 `p4_hub_share` (cross-target backward intersection; effort M)
- **Borrows:** [ESP16] computes bounds for every node once and every pulse reuses them. Here the backward sets of all targets are computed once and intersected.
- **Idea:** a value u that lies within one or two steps of several targets is a hub. Build it once, even though it is not a target.
```
for t in remaining: Bt = backward sets B1, B2 of t (operands in S)
cands = values in >= 2 different Bt
      + gcd(ti, tj), |ti - tj|, ti // tj and ti % tj for target pairs
      + optional radix kit (B, B^2, small digits) for independent
for u in cands:
    gain(u) = sum_t max(0, price[t] - steps_t(u)) - price(u)
build the best u with gain > 0, pin it, reprice; repeat (max ~10 hubs)
then run the P3 loop; unpin a hub when its dependents are built
```
- **Pricing:** `price` comes from the P3 table or a small-budget Planner. `steps_t(u)` is the backward depth at which u was found.
- **Needs:** a persistent pin set in `Machine` (new; today pins live only inside `emit_tree`).
- **Gain:** the largest expected one. Shared and mixed 10-20%, multiplicative 5-10%. About 40% of targets there are exact multiples of another value (REPORT §5). Independent gains only through the radix kit, which is not a pulse idea.
- **Risk:** the gain estimate double-counts when two hubs serve the same targets. Reprice after each hub. Pinned hubs consume registers.

### P5 `p5_pulse_order` (target-ordering pulse with path completion; effort M)
- **Borrows:** the [ESP16] elementary-path view, and [WCR14] queueing (δ = 2), best promise and path completion. Rollback is adapted.
```
state = (Machine clone, mask of built targets, g = instructions so far)
UB, best = len(base), base
Q = [root]                                   # priority queue on psi
while Q and time left:
    s = pop min psi
    if s.g + |remaining(s)| >= UB: continue  # admissible bound
    DFS from s to depth delta = 2 over next-target choices:
        children = top-3 targets by price(t | S)   # P3 table or beam
        emit plan; g += tree_cost
        rollback: if order (.., tk, tj) costs >= order (.., tj, tk): prune
        label: keep <= 3 best g per mask ([CSP13] Q = 3); prune if worse
    at depth delta: completion = cheap greedy (v1 loop, budget 100)
        run on a clone, suffix only
        if s.g + len(completion) < UB: update UB and best
        psi = s.g + len(completion); push to Q
return best
```
- **Completion cost:** estimated at 0.1-0.2 s each, not yet measured (`greedy_from` with budget 100, which is only ~2% worse than budget 1000 per REPORT §5). That allows 10-40 completions per puzzle within the budget.
- **Difference from the paper:** in [WCR14] a min-cost completion proves the prefix is finished. Here the completion is heuristic, so it only updates the incumbent, like the paper's min-weight case. It never prunes.
- **Rollback caveat:** every target must be visited, so "skip v_k" becomes "swap the last two".
- **Gain:** shared, mixed and multiplicative 3-6%, independent 1-2%. This is rollout over orderings, and v2 over v1 already gave 5%.
- **Risk:** time. Never worse by construction, since UB starts at `base`.

### P6 `p6_pulse_target` (per-target pulse; effort S)
- **Borrows:** the [CSP13] recursion with bound pruning, and best-promise child order.
- **Idea:** inside the v2 loop, replace the top-3 beam with the `_search(n, depth, ub)` of §3. It uses a node budget per target, the beam plan as incumbent, and a wider arc set: squaring, `t = x / a` when `t·a ≤ limit`, and all a ∈ S rather than the 3 best.
```
c0, plan = beam plan for t
for ub in (c0 - 1, c0 - 2, ...) while nodes left:
    r = _search(t, 0, ub)          # fail-memo keyed (n, ub)
    if r fails: break
    plan = r
```
- **Gain:** 1-3% everywhere. The ceiling is low: raising the budget from 100 to 1000 gave only −2.3% (REPORT §5), so the grammar is the limit, not the search.
- **Risk:** low. The fail-memo is the one subtle part. P3 and P5 reuse its `ub` plumbing.

### P7 `p7_segment_polish` (tight-budget re-solve; effort M)
- **Borrows:** [ESP16]'s observation that over-constrained problems are solved fast, and bound pruning against a fixed incumbent.
```
prog = best of the other policies
1. liveness pass: delete instructions whose result is neither a first
   target coverage nor read before being overwritten
2. cut prog into segments, one per newly covered target
   for each segment (length L, register state S before it)
       whose only live export is its target:
       plan = search for the target from S with budget L - 1
              (level tables first, then the P6 pulse)
       if found: splice it in, using registers dead at that point
3. check_program on the result; keep it only if valid and shorter
```
- **Gain:** 1-4%, plus whatever dead code exists.
- **Risk:** register renaming bugs. `check_program` guards against them. Never worse by construction.

## 5. Order and protocol

**Order.**
1. P6 (S). It supplies the `ub` and fail-memo plumbing and `Machine.clone`.
2. P3. It supplies `BudgetTable`.
3. P4. Largest expected gain; needs P3's backward sets.
4. P5. Needs clone and prices.
5. P7. Polishes whatever wins.

P4 and P5 are expected to pay more than deeper per-target search, for the reason given under P6.

**Protocol.**
- Run `scripts/solve.py --puzzles data/practice_puzzles.csv --policies <list>` for each policy alone and for the portfolio.
- Record the per-family ratio against the lower bound (baseline: independent 14.26, mixed 11.01, shared 7.70, multiplicative 4.63, tiny 1.42), the wins per policy, the number of failures or timeouts (must be 0), and the wall time.
- Budget: as in §4, 7-14 core-seconds per puzzle in total. Record seconds per puzzle for each policy.
- Adopt a policy if it improves the portfolio total by at least 0.5% on practice. Then run the scored set with `--keep-best` against the previous submission, and re-verify the CSV from disk before submitting.
- Log prune counts by rule, as in [ESP16] Table 5.

**Honest expectation.** The five together plausibly bring the practice ratio from 9.45× to roughly 8×. Reaching the leaders (about 4.6×) needs a better construction for independent and mixed targets (shared radix or digit tables). None of the pulse papers supplies that. P4 is the natural place to host it.
