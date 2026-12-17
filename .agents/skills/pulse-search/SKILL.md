---
name: pulse-search
description: Design, implement, or audit Pulse branch-and-bound for constrained shortest paths and implicit combinatorial search. Use for resource bounds, elementary paths, dominance, rollback, completion oracles, bidirectional joins, or checking whether a search can certify optimality.
---

# Pulse search

Use this workflow for minimization. Reverse the inequalities for maximization. Match the requested deliverable to the task. For an audit, focus on the proposed rule and produce a proof or counterexample. For implementation, start with a small reference solver and test before optimizing.

Read [the playbook](references/playbook.md) for the model template, traversal pseudocode, pruning conditions, worked examples and regression checklist. Use the routing example to test resource tradeoffs and the arithmetic example to test shared work.

## 1. Define the contract

- Identify the objective, units, start, terminal conditions, constraints, independent verifier and practical budget. Distinguish a feasibility query, proof of optimality, and best solution within a time limit.
- Distinguish the original problem, a relaxation, a restricted candidate set and a local repair. State what bounds transfer between them. A shortlist within a relaxation gives no automatic bound for the original model.
- Compare with a simpler baseline such as dynamic programming. Explain when Pulse adds value.

## 2. Derive the search

- Specify a vertex, label, resource transitions, arc costs, predecessor trail and termination argument. Try two prefixes with the same proposed key but different legal suffixes. Preserve any history needed to tell them apart.
- Choose forward or reverse expansion based on branching and generation cost. For a reverse model, show every legal solution can be reconstructed. For a join, specify compatibility, overlapping costs and what happens when either frontier arrives last.
- Seed a feasible incumbent U by replay. Derive a lower bound LB on remaining cost. For strict improvement prune when accumulated cost plus LB is at least U. Preserve equality when ties matter.

## 3. Justify every shortcut

For each proposed rule, state its assumptions, why it preserves the required solutions, a breaking case if an assumption is removed, and a test. Use the playbook for resource discretization, visited sets and rollback.

- Require a continuation argument for dominance. Include resource replenishment, obligations, waiting and path history where relevant.
- Reuse a failure only within its certified context and allowance. A timeout, an incomplete join, or a failed heuristic completion leaves the question unresolved.
- Use a learned score for ordering. Keep complete coverage for a proof. If capping a beam or restricting recipes, mark the resulting scope.
- Tighten U only with a feasible witness. Preserve unresolved branches and a valid global bound on interruption. If no global bound is known, report it as unknown.

## 4. Validate and decide

Compare with independent enumeration on tiny cases. Replay witnesses, check lower bounds against true suffix optima and test each prune individually. Include changed budgets, equality, interruptions and an infeasible instance. If execution is unavailable, identify the untested claims.

Measure branch generation, oracle and index costs, proof count, peak memory, and final verified objective against a simpler control at equal total CPU. Separate local improvements from downstream execution costs.

Return the model, scope, pruning evidence, validation results and next bottleneck. For a solver run, give the best verified cost, certified bound, unresolved work and reproducible command. Claim global optimality only after a matching valid bound or exhaustive exclusion of all better solutions.
