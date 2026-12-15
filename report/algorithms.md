# Implemented algorithms: pseudocode, oracles, and comparison with the pulse papers

This describes the code as implemented in v4 (Kaggle 230,777), not as designed. Paper keys are
**[CSP13]** Lozano & Medaglia 2013, **[WCR14]** Bolívar, Lozano & Medaglia 2014, and **[ESP16]** Lozano, Duque & Medaglia 2016.

## 0. Common building blocks: the "oracles"

The pulse papers rely on exact sub-solvers, e.g. Dijkstra or a pulse run at each budget level. We have none of these for most targets.
This table lists what plays each role here.

| Role | Papers | Here | Exact? |
|---|---|---|---|
| **Feasibility check** | resource ≤ T | `verify.check_program`: exact replay of the Kaggle rules | exact; Kaggle agreed 4 out of 4 times |
| **Cost to reach the sink** | backward Dijkstra on cost (CSP13), pulse bounding phase (ESP16) | **Planner**: beam search over decompositions. It returns *a* plan for target t from register set S, which is an **upper bound** on the cost | heuristic |
| | | **BudgetTable** (P3): exact cost of t from S when it is ≤ 3, and exact cost 4 within a restricted search space | exact ≤ 3 |
| **Lower bound** | backward Dijkstra (admissible) | `|remaining targets|` (each instruction makes at most one new target), plus the BudgetTable lower bound (≥ 4 if no plan of cost ≤ 3 exists) | admissible, but weak |
| **Primal bound / incumbent** | first feasible path; preprocessing (WCR14) | the v2 greedy program | heuristic |
| **Path completion** | min-cost path to the sink (WCR14 §3.2) | `complete_from`: greedy cheapest-next from a cloned machine | heuristic, so it updates the upper bound but never prunes |

**Planner (the cost oracle for one target)**: v1, `solver.py`
```
plan(t | S):
  if t in S:            return leaf                       # cost 0
  if t in P(S):         return one-step node              # P = {a op b : a,b in S}
  if two_step(t):       return 2-step node                # t = x op c, x in P
  return search(t)                                        # beam search, budget B

search(n, depth):                                         # memoised on n
  candidates over a in S:
    n = a*q + r   (radix step, recurse on q and r)
    n = a*(q+1) - s
    n = a ± d     (only if d ≤ n/2, or d is already in S or P)
    n = 2m, n = (n-1)+1                                   # always-available fallbacks
  rank them by the heuristic h (0 in S, 1 in P, else ~log n / log max S)
  expand the best `beam` (3); after `budget` expansions, keep only the best 1
  return the cheapest tree found
```
`Machine` emits a tree with LRU register eviction. Values are pinned until their last use within the tree.

## 1. v2: cheapest-next (the baseline every policy is compared against)
```
m = Machine(puzzle)
while targets remain:
    price every remaining t with Planner(S = values in registers, small budget)
    t* = argmin price (ties -> smaller t)
    if price(t*) > 2: replan t* with full budget, keep the cheaper plan
    emit plan(t*)
```
Analogy: a greedy nearest-neighbour path over targets, where each arc's cost depends on the path so far.

## 2. P5 `p5_pulse_order`: best single policy (shortest program on 493 of 1,000 scored puzzles)
```
UB, best = len(v2), v2                                   # primal bound = greedy incumbent
labels   = {}                                            # remaining-set -> best g (dominance)
Q        = priority queue keyed by (psi, -depth)         # best-promise queue [WCR14 §3.4]

dfs(m, depth, left):                                     # pulse, depth-limited [WCR14 §3.3]
    if deadline: stop
    m = forced(m)                                        # take every 1-step target, no branching
    if no targets remain: update UB if shorter; return
    if left == 0:                                        # pulse queueing: park the pulse
        psi = g(m) + len(complete_from(clone(m)))        # path completion [WCR14 §3.2]
        if g(m) + len(completion) < UB: UB, best = ...   #   updates the incumbent only
        push (psi, m) into Q; return
    for t in top-k cheapest remaining targets (k=3, Planner prices):
        ch = clone(m); emit plan(t) on ch                # arc = "build t next"
        if g(ch) + |remaining(ch)| >= UB: prune          # bound pruning [CSP13 §3.3]
        if labels[remaining(ch)] <= g(ch): prune         # dominance on the set of built targets
        labels[remaining(ch)] = g(ch)
        dfs(ch, depth+1, left-1)

dfs(root, 0, delta=2)
while Q and time left:
    pop the state with minimum psi; re-check bound and label; dfs(state, depth, delta=2)
return best                                              # never longer than v2
```
| P5 element | Paper equivalent | Difference |
|---|---|---|
| state = targets built so far + register contents | ESP16 node + visited set (elementarity) | a path must visit **every** target, and its arc costs depend on the path |
| bound `g + |remaining| ≥ UB` | CSP13 bound pruning `c(P) + c(v) ≥ c̄` | our lower bound is the trivial "1 per target", not Dijkstra |
| `labels[remaining]` | CSP13 label dominance (Q = 3 labels) / ESP16 rollback | 1 label per set of built targets; it ignores register contents, so it may prune good paths |
| depth δ = 2 then queue | WCR14 pulse queueing (best δ = 2 there as well) | same |
| psi = g + greedy completion | WCR14 best promise `c(P) + c(min-cost completion)` | our completion is heuristic, so psi is an estimate, not a bound |
| completion updates UB | WCR14 path completion | the paper also *prunes* when the min-cost completion is feasible. We can't, because nothing guarantees optimality |
| top-k = 3 children | full arc set | a beam restriction, so the search is not exact |

## 3. P3 `p3_backward_budget`: the backward budget idea
```
while targets remain:
    S = values in registers
    T = BudgetTable(S, K = 4)                            # bounding levels, cheapest first
    for k in 0..K:                                       # most budget-constrained first [ESP16 §4.2]
        hits = { t : t can be built from S in exactly k steps (witness plan) }
          k=0  t in S
          k=1  t in P(S)
          k=2  two_step
          k=3  4 shapes: chain, self-op, P×P, diamond                   (exact)
          k=4  backward sets B1(t), B2(t) = predecessors of t           (backwards)
               met against forward F2; plus P×F2, self-op, radix         (restricted search space)
        if hits: break
    if hits:
        t* = the hit appearing in most other targets' backward sets (tie-break), then smaller t
        emit the witness of t*
    else:
        one v2 round (Planner prices)                    # fall back to the heuristic oracle
    adaptive: if levels >= 3 keep missing, probe them only every 3rd round
    deadline: tables until 80% of the time limit, then v2 rounds, then v1
```
| P3 element | Paper equivalent | Difference |
|---|---|---|
| levels k = 0..4, tightest first | ESP16 bounding phase: τ = t̄ − Δ, …, solved most constrained first, Δ = 1 instruction | ESP16 bounds every node for every level once. We rebuild tables each round because S changes |
| backward sets B1/B2 met against forward F2 | ESP16 "backwards" along the resource axis; CSP13 backward Dijkstra | ours walks backwards over **values** (predecessors of t). It's closer to bidirectional search, which ESP16 says doesn't apply to its problem |
| exact cost ≤ 3, lb ≥ 4 otherwise | the r(v, τ) table, with ∞ when infeasible | ours stops at K = 4, because B3 is too large in Python |
| used to pick the next target | used to prune pulses | P3 uses it for **pricing**. Pruning inside a search is what P5 + P3 would add (the next step) |

## 4. P6 `p6_pulse_target`: a pulse inside one target
```
for each round of the v2 loop:
    c0, plan = Planner beam plan for t*
    if 4 <= c0 <= 8:                                     # only where a gain was observed
        for ub in c0-1, c0-2, ...:                       # tighten the budget [ESP16 idea]
            r = dfs(t*, ub)                              # pulse over decompositions with a wider
                                                         # arc set (all a in S, x/a, squaring)
              prune if cost + lb(child) >= ub            # lb: 0 / 1 / 2 / 3 levels
              fail-memo keyed on (n, ub)                 # a failure is only valid for that budget
            if r fails or node budget is spent: break
            plan = r
    emit plan
```
This is CSP13's recursion with bound pruning, applied to a single target. Its gain was small (−0.9%), because the arc set limits it more than the search depth does.

## 5. Strategy summary

| Pulse strategy | Where we use it | Effect |
|---|---|---|
| DFS pulse with bound pruning | P5 (over target order), P6 (within a target) | P5 −3.8%, P6 −0.9% on the practice subset |
| Primal bound from a heuristic | v2 is the incumbent in P5, P6, P3 and P4 | guarantees we're never worse than v2 |
| Path completion | P5 (greedy completion → UB, psi) | main source of P5's improvements to the incumbent |
| Pulse queueing δ = 2 + best promise | P5 | same δ as WCR14 found best |
| Dominance / rollback | P5 labels on the set of built targets | heuristic: ignores register contents |
| Bounding phase (backwards, by budget level) | P3 BudgetTable | −1.5% when used for pricing |
| Exact lower bounds (Dijkstra) | **none**: only `|remaining|` and table levels | why our searches are heuristic, not exact |

**Main conceptual gap vs the papers.**
- The papers have a cheap **exact** oracle: shortest paths on a fixed graph. It gives both admissible bounds and optimal completions, so pruning is provably safe and the search is exact.
- Here the graph is implicit and infinite, and arc costs depend on what is already in the registers. Our cost oracle (Planner) is a heuristic upper bound, and the only admissible lower bound is weak.
- So every policy is a **pulse-shaped heuristic search** anchored on a greedy incumbent. Its guarantee is "never worse than v2", not optimality.
- The next lever is to make the oracle exact over a wider range. Feeding P3's exact table into P5's child pricing does that (work in progress).
