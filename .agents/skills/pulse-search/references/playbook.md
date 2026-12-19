# How to design and validate a Pulse search

## Context

A Pulse search propagates a partial path depth first. At each state it tries to rule out impossible or uncompetitive continuations, or to finish the path cheaply. The hard part is deciding **which information about the prefix the future still needs**. Getting this wrong can produce a very fast solver with a false optimality claim.

Use this guide before implementing a search or borrowing a pruning rule from another problem. It assumes minimization. Reverse inequalities consistently for maximization.

## When to apply

Use Pulse when feasible solutions have a sequence of decisions, a partial solution can be extended cheaply and a bound or completion can avoid substantial enumeration. A graph can be generated lazily. If an ordinary shortest path or a small dynamic program already solves the problem, use that as the baseline. When expanding even one state is unaffordable, first restrict the question to a small neighborhood or improve candidate generation.

Choose the result you need before choosing the search.

| Question | What settles it |
|---|---|
| Can a solution cost at most B? | One replayed witness settles yes. Exhaustive exclusion through B settles no. |
| Is this incumbent optimal? | A feasible incumbent and a valid global lower bound meeting its cost, or complete exclusion of every strictly better solution. |
| Which listed action is best? | Compare forced actions with identical scope and continuation rules. Restricted optimality covers only the supplied alternatives. |
| Can we improve a score within 2 seconds? | Compare verified final solutions at equal total cost. Keep a fallback and report failures. |

## Guidance

### 1. Write a model before writing a traversal

Fill this in for the new problem. A vertex is the place where labels can be compared. A label carries the remaining history relevant to those comparisons.

```text
Objective and units =
Start, legal terminal states and independent replay =
Vertex and full label (including irreversible history) =
Arc, preconditions, transition and incremental cost =
Resources, replenishment rules and terminal obligations =
Why all legal solutions are representable =
Why search terminates, including zero-cost cycles =
Relaxations, restrictions and direction of bound transfer =
Tiny independent reference and first counterexample to test =
```

**State sufficiency test.** Construct two prefixes with the same proposed key. Can one use an arc, finish more cheaply, or satisfy a terminal condition that the other cannot? Add the missing history, prove a one-way dominance relation, or keep separate labels.

| Component | Resource-constrained elementary route | Arithmetic program with unlimited retention |
|---|---|---|
| Vertex | Current location | Current set of available values, or reverse set of unmet demands |
| Label | Cost, time, load, visited set and any service commitments | Writes spent or remaining, plus fixed starts, limit and goal context |
| Arc | Travel and service respecting restrictions | One legal arithmetic write, or undo a possible last required write |
| Terminal | Destination with all required service complete | All targets produced, or no reverse demands |
| Easy relaxation | Ignore elementarity or an expensive resource | Keep every value forever |
| Missing physical history | Time windows, precedence or pickup obligations | Slot contents and targets previously achieved if overwrites are allowed |

A relaxation admits every original solution at no higher cost. Its optimum is a lower bound. A restricted candidate list may exclude the optimum. A feasible restricted solution gives an upper bound only after validation in the model being bounded. A shortlist inside a relaxation has no automatic bound direction for the original problem.

### 2. Build the reference search first

Seed the incumbent with a feasible solution from a cheap heuristic. An incumbent is optional. Keep a predecessor trail for replay. The skeleton below searches for a strict improvement over U. Use a finite horizon, a proven cycle rule or another termination argument. For integer costs, deciding cost ≤ B is equivalent to seeking cost < B + 1.

```text
visit(label L, cost g, path):
    if interrupted: mark unresolved and return
    if provably impossible(L): return
    if g + lower_bound_on_remaining_cost(L) >= U: return
    if a valid dominance proof covers L: return
    if terminal(L):
        replay path and update U if better
        if terminal is absorbing: return
    try an optional completion and update U only after full replay
    if g + lower_bound_on_remaining_cost(L) >= U: return
    for each legal extension in promising order:
        apply extension, recurse, undo every changed field
        propagate interruption and proof scope
```

If enumerating every tied optimum, keep equality branches. If negative costs are possible, even zero may overestimate the remaining cost. A terminal may still admit a profitable continuation. Prove the bound and termination conditions in that model.

Maintain separate outcomes for a replayed feasible solution, certified infeasibility through a specified budget, and unresolved search. An interrupted optimization can have both a feasible incumbent and an unresolved gap. A depth-first stack's current bound says nothing about cheaper pending siblings. Report a global bound only if it covers the entire unresolved frontier or follows from a separate certificate.

### 3. Add one acceleration at a time

| Mechanism | Safe use | Typical mistake |
|---|---|---|
| Feasibility | Compare a necessary resource requirement with what can actually be supplied | Ignoring a future replenishment or waiting opportunity |
| Cost bound | Solve an easier completion problem. Combine valid lower bounds on the same cost by maximum | Adding overlapping estimates that charge shared work twice |
| Completion | Construct a legal suffix, concatenate and replay it to tighten U | Treating failure of a greedy completion as proof |
| Elementarity | Track visited vertices where repeats are forbidden | Forbidding a return that can replenish a resource or deliver an obligation |
| Dominance | Prove every continuation of the discarded label can be matched at no greater total cost | Comparing labels by cost alone |
| Rollback | Remove a detour only if the earlier state covers the later state's continuations at no higher cost | Caching an ancestor-dependent cut as an unconditional failure |
| Ordering | Try expected good completions first, including a learned order | Dropping low-ranked actions in a run advertised as exhaustive |
| Pausing | Suspend expensive labels and resume all unresolved ones before declaring a proof | Discarding the queue when a beam fills |

For an elementary route with monotone consumed resources, identical commitments and cost-independent waiting, label A at the same vertex can dominate B if A costs no more, consumes no more of each resource, and has visited a **subset** of B's vertices. A retains at least B's legal future. With mandatory visits, include remaining obligations in the comparison. Earlier arrival helps only if A can replicate B's timing and cost. For state-dependent travel, charging, negative reduced costs or nonmonotone resources, re-prove each condition.

**Memoization.** A clean failure with remaining allowance b excludes smaller allowances in the same context. Store the strongest proven threshold. A success at cost c gives a witness for larger allowances. Include all changing legality assumptions in the key. Cache a failure only when its proof is independent of the current ancestor chain, temporary incumbent and search limits, or encode those conditions explicitly. A cutoff against U is evidence only for the excluded budget.

### 4. Design resource-indexed oracles

An oracle answers a specific question about a suffix. Give each one a scope, an input key, a bound or executable witness, a completeness flag and a CPU budget.

1. Start with inexpensive structural bounds at every node. Call costly exact subproblems selectively where their answers may actually cut the branch.
2. For a remaining resource r, define F(v,r) as the least relaxed completion cost with **at most** r available. If larger allowances can only help, F is nonincreasing. Precompute the most constrained budgets first. Relax visited history or capacity only in a direction that admits all real continuations.
3. If r = 7 and the table contains 5 and 10, use F(v,10) as a lower bound. F(v,5) may overestimate. For a consumed-resource index, derive the direction again. An unfinished table entry is unknown unless it carries a valid bound.
4. For multiple goals, taking the maximum of individual necessary costs is safe for a joint completion when each is a relaxation of that completion. A sum requires a disjoint-cost or cost-partition proof. For subset queries, keep any omitted targets eligible as shared intermediates under the original charging rules.

### 5. Decide which way to search

Run forward when successors are cheap to enumerate. Run backward when a required outcome has few possible producers. Reverse search must enumerate all relevant predecessors or be labeled restricted. Measure branching and cost per expansion at several depths in both directions.

For bidirectional search, define a join predicate and a cost identity before implementing indexes. In routing, reconcile endpoint, resource use, time compatibility, visited-set intersection and service costs paid on both sides. In construction, one executable prefix must support the suffix's simultaneous requirements. Never combine mutually exclusive prefixes for free.

Check joins on arrival from either side. Try a bounded bridge for unmet requirements only if the combined lower bound can improve U. A verified join tightens U. Absence of a match proves nothing without a complete separator and coverage argument. One safe design retains a complete one-sided search and uses the other frontier solely for completions.

Track pairs considered, compatible pairs, cost rejections, replay failures, improvements at arrival and improvements over the final one-sided result. A faster first incumbent can still leave a worse final answer if maintenance displaces productive search.

## Examples

### A cheaper prefix can lose the only route

Take a directed graph with a time budget of 7. Each edge has (cost, time).

| Edge | Cost | Time |
|---|---:|---:|
| s → v | 1 | 6 |
| s → a | 2 | 1 |
| a → v | 1 | 1 |
| v → t | 2 | 4 |

At v the labels are (1,6) and (3,2). Retaining only the cheaper prefix loses the solution. A reverse minimum-time table gives 4 at v, so the first label needs 10 time units and is infeasible. The second finishes at cost 5 and time 6. The minimum remaining cost at v is 2. Once the second path is replayed, a remaining branch with g + LB ≥ 5 cannot improve it. Increase the time budget to 10 and the previously infeasible path wins at cost 3. A failure cached at remaining allowance 1 cannot reject allowance 4.

### Regression: a wrong bound can pass every route test

Run `python3 scripts/check_bounds.py` from the skill directory. The independent reference enumerates simple paths by permutation. The optimized search uses a relaxed shortest-cost table and a time cutoff. The fixture includes a deliberately wrong root bound of 5. The path S → A → C → T costs 4 and takes 9 units, so that bound is invalid at budget 9.

With no initial incumbent, the root test never prunes. The root is visited once, before any complete route has been found. Changing outgoing arc order alone cannot expose this error. The script checks the bound directly and adds a feasible cost-5 direct route in a second fixture. Seeding that route makes the invalid bound prune the root and return 5 instead of 4.

A second failure can come from the incumbent itself. At budget 1 the cost-4 route takes too long. Seeding it without replay would report a cheaper but infeasible answer. Recheck the route and recompute its cost every time the instance, constraints or budget change. Include a case where no solution exists.

When adapting this test, enumerate labels independently of the algorithm being checked. For each feasible prefix, keep its visited history and remaining resources fixed. Compare each bound to the cheapest suffix from that label in the same units. For infeasible labels, check that any feasibility cut never rejects a feasible continuation. For dominance, compare both histories and demonstrate that the retained label can replace every relevant continuation. For a state-dependent bound, checking just one value per vertex is insufficient.

### Santa as a reverse search over obligations

Fix starting values S and the value limit. In the unlimited-retention model let D be the distinct unmet demands outside S and b the remaining writes. Pick a possible last output v in D. For every legal recipe v = a op c, form

```text
R  = D minus {v}
D' = R union ({a,c} minus S)
f  = number of distinct operands outside (S union R)
b' = b - 1
slack' = b' - |D'| = (b - |D|) - f
```

Every absent demand costs a write. Negative slack proves impossibility. At zero slack only f = 0 can work. The identity itself restates the cardinality bound. A stronger oracle must eliminate additional branches cheaply enough to matter. Enumerate possible last outputs as well as recipes unless a proof justifies a fixed order. Reverse the recorded recipe sequence for replay.

With identical starts, limits and rules, failure to satisfy D in b writes excludes supersets of D in at most b writes. The converse fails. From {2} with limit 10, producing {1,4} in one write is impossible, yet either singleton is feasible by division or multiplication.

**Shared work changes the budget.** From {2} with limit 65,536 and goals {16, 65,536}, successive squaring yields 4, 16, 256, 65,536. Exactly two results are outside the goals. A per-goal generator allowing only two intermediates cannot reach 65,536 because even three writes reach at most 256. The missing candidate says nothing about joint feasibility. A useful tiny regression is to require a joint witness at four writes and reject three.

**Local repairs.** Remove a set N of definitions. The obligations are removed targets and removed values used by retained code. Grant only starts and retained values constructible independently of the removed region. For a strict reduction in distinct virtual writes the helper budget is |N| − 1 − |D|. Reject cyclic imports. A proof applies to that boundary and cost model. Splice, allocate and replay the full program with the independent program verifier before claiming a physical saving.

## Why this matters

A search can fail in three different places. Count how often the generator supplies a real choice, how often the selector improves its local objective, and how often the improvement survives execution. Instrument each stage before training a ranker or widening a search.

| Observed result in this project | Transferable decision |
|---|---|
| [U6 integration](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7809580829) spent 99.9% of CPU on generation. None of 193 unresolved cuts had generated alternatives covering all four obligations. | Check coverage and cost of producing alternatives before optimizing selection. |
| [U7 construction](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7811580054) reduced virtual writes by 36 across 37 puzzles but added 45 extra allocation writes relative to control. The physical total rose by 9. | Measure the downstream objective. Hold the definition graph fixed when diagnosing scheduling. Changing pool width also changes construction. |
| [Join audit](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808483634) found many apparent improvements against the incumbent at arrival, with far fewer surviving final comparison. | Compare against the completed one-sided solver with equal resources. |

These observations apply to the tested configurations. They do not prove a general limit on Pulse, bidirectional search or decomposition.

### Before handing the solver to another agent

1. Build an independent tiny enumerator. For every reachable tiny state verify LB ≤ exact remaining cost and replay every claimed upper bound. Check each prune individually, including cases where the final optimum happens to be unchanged.
2. Compare no pruning, each rule alone and the combined solver. Include repeated operands or vertices, equality at a resource limit, changed contexts, a late forward arrival, forced interruption and a case with no solution. Preserve the smallest disagreement as a regression.
3. Freeze representative cases, seeds, solver revision and total CPU. Measure preprocessing, memory, nodes, generator coverage, oracle calls, cache hits, successful completions, proof counts, verification failures and final cost. Compare the strongest simpler control at matched CPU. Separate development tuning from held-out confirmation.
4. If a learned policy orders actions, retain full coverage in proof mode. Under identical continuation rules, UB(A) < LB(B) certifies a preference even if neither optimum is known. Overlapping intervals remain undecided. Measure how many such preferences actually change a choice.
5. Report the scope, witness, bound, unresolved work and next bottleneck. Stop expanding a technique if it saves nodes but loses time without gaining proofs or improving final solutions. A negative experiment is useful when the next agent can tell which hypothesis it tested.

## Related

- [Lozano and Medaglia, constrained shortest path](https://doi.org/10.1016/j.cor.2012.07.008) for the original Pulse framework.
- [Lozano, Duque and Medaglia, elementary shortest paths](https://doi.org/10.1287/trsc.2014.0582) for resource-indexed bounding and elementarity.
- [Cabrera and colleagues, bidirectional Pulse](https://doi.org/10.1002/net.21960) for two-frontier search.
- [Santa experiment summary](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7811672102) and [pinned experimental solver sources](https://github.com/mabolivar/kaggle-santa-2026/tree/27d340a7ca3a97de3642425cb11f308f7d9a6b56/src/santa). The experiments live on research branches. This guide can be used independently.

## Adversarial checks

Run `python3 scripts/check_search.py` from the skill folder. These graphs are directed. Each edge has a positive integer travel time and a possibly negative cost. The goal is absorbing. No vertex may repeat in the elementary tests.

- **Elementarity.** With budget 4, S-A-T costs 6. The detour A-C-A would reduce the cost to 4 but repeats A. Acyclic inputs never exercise this rejection.
- **History in dominance.** S-A-C reaches C earlier and cheaper than S-B-C. Only the second prefix can still use C-A-T. Omitting the visited set loses the optimum of 1 and returns 5.
- **Interruption.** Force a stop before the first witness and again after finding a cost-9 path while a cost-2 path is pending. Neither stop certifies a final answer. Test an exhausted infeasible budget separately.
- **Negative costs.** The finite relaxation in these tests performs |V| − 1 passes. Every elementary suffix has at most that many edges, so its cost is bounded below by the table entry, even if the relaxation admits cheaper walks. A negative cycle invalidates interpreting the table as an unrestricted shortest-walk optimum. Re-derive the bound for models permitting revisits.
- **Differential testing.** Compare against prefix and suffix permutations with costs, resources and history held fixed. Vary bound and dominance independently. Reproduce a failure with the printed seed, edge data, budget and order.

### When replenishment changes the model

A legal return may be essential. For positive integer travel times and a finite deadline, use a time-expanded graph as a tiny independent reference. An arrival at a charger is legal only if the incoming leg is affordable. Apply the stated refill rule after arrival, and record any cost, duration, capacity or visit restriction. More charge can dominate less only when every continuation is still possible at no greater cost. If zero-time cycles are allowed, supply a separate termination argument.

Run `python3 scripts/check_charging.py` for the contrasting case. With deadline 4 and capacity 4, the cheapest path S-A-R-A-T costs 4. Forbidding the second visit to A loses that solution. The reference computes minimum suffix cost for every vertex, time and charge by backward dynamic programming. The extra R-T shortcut fixture makes refilling before the incoming edge is affordable visibly wrong. This matters because a premature refill can also be masked by an expensive outgoing leg.
