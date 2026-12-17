---
name: pulse-search
description: Design, implement, or audit Pulse branch-and-bound for constrained shortest paths and implicit combinatorial search. Use for resource bounds, elementary paths, dominance, rollback, completion oracles, bidirectional joins, or checking whether a search can certify optimality.
---

# Pulse search

For a solver task, deliver the solver and a runnable correctness check. Include the four section 4 results in the final response, even for a tiny example.

Use this workflow for minimization. Reverse the inequalities for maximization. Match the requested deliverable to the task. For an audit, focus on the proposed rule and produce a proof or counterexample. For implementation, start with a small reference solver and test before optimizing.

Read [the playbook](references/playbook.md) for the model template, traversal pseudocode, pruning conditions, worked examples and regression checklist. Use the routing example to test resource tradeoffs and the arithmetic example to test shared work.

## 1. Define the contract

- Identify the objective, units, start, terminal conditions, constraints, independent verifier and practical budget. Distinguish a feasibility query, proof of optimality, and best solution within a time limit.
- Distinguish the original problem, a relaxation, a restricted candidate set and a local repair. State what bounds transfer between them. A shortlist within a relaxation gives no automatic bound for the original model.
- Compare with a simpler baseline such as dynamic programming. Explain when Pulse adds value.

## 2. Derive the search

- Specify a vertex, label, resource transitions, arc costs, predecessor trail and termination argument. Try two prefixes with the same proposed key but different legal suffixes. Preserve any history needed to tell them apart.
- Choose forward or reverse expansion based on branching and generation cost. For a reverse model, show every legal solution can be reconstructed. For a join, specify compatibility, overlapping costs and what happens when either frontier arrives last.
- Before using any incumbent U, replay its witness under the current instance and budget and recompute its cost. Reject or ignore stale, infeasible or unverifiable seeds before pruning. Derive a lower bound LB on remaining cost. For strict improvement prune when accumulated cost plus LB is at least U. Preserve equality when ties matter.

**Replenishment.** If returning to a vertex can restore a resource, model the refill as an explicit transition or arrival rule. Check affordability before applying an arrival refill. Include the resource level, any one-use rights and remaining budget in the label. Prove termination separately from elementarity. Compare with an independent time-expanded reference and include a case where every optimal route revisits a vertex.

## 3. Justify every shortcut

For each proposed rule, state its assumptions, why it preserves the required solutions, a breaking case if an assumption is removed, and a test. Use the playbook for resource discretization, visited sets and rollback.

- Require a continuation argument for dominance. Include resource replenishment, obligations, waiting and path history where relevant.
- Reuse a failure only within its certified context and allowance. A timeout, an incomplete join, or a failed heuristic completion leaves the question unresolved.
- Use a learned score for ordering. Keep complete coverage for a proof. If capping a beam or restricting recipes, mark the resulting scope.
- Tighten U only with a feasible witness. Preserve unresolved branches and a valid global bound on interruption. If no global bound is known, report it as unknown.

## 4. Check correctness before claiming exactness

For implementations and audits, report each check below as passed, failed or untested with evidence. For a design, specify how to run each check. If a check fails, fix or disable the rule, keep the smallest counterexample and rerun the checks. Never infer admissibility from correct final answers alone.

1. **Independent truth.** Enumerate tiny legal solutions without the optimized search, caches or pruning. Replay every returned witness and compare objective and feasibility. Include an infeasible budget, exact equality and changed contexts.
2. **Every bound.** Compute bounds from the instance. If using zero for the remaining cost, explicitly justify why no legal suffix has negative cost. Derive the inequality for the general case. On tiny fixtures enumerate every reachable label, including the root, terminal and labels never visited by the optimized solver. Verify each lower bound and the combined bound against the exact remaining cost from that label, with its resources and history. Check claimed impossibility separately. Inject a deliberately excessive bound at a feasible label to show the test catches it.
3. **Pruning and order.** Compare each shortcut alone and together against the reference. Test forward, reversed and seeded shuffled arc orders (all permutations when small). Vary the initial incumbent between absent, a replayed suboptimal witness and an optimal witness when available. Add a seed feasible only under a looser budget. Require rejection or the same answer as an unseeded run. When the reference has no solution, assert that the solver also has none after exhaustive search. Compare costs, allowing different tied witnesses. Test interruption and cache reuse where supported.
4. **Proof scope.** State coverage, termination, the bound or exclusion argument and any unresolved work. Tests can expose mistakes. A global certificate still requires a matching valid bound or exhaustive exclusion of every better solution in the original model.

Run `python3 scripts/check_bounds.py` from the skill directory for the [worked regression](references/playbook.md#regression-a-wrong-bound-can-pass-every-route-test). Run `python3 scripts/check_search.py` for the [adversarial cases](references/playbook.md#adversarial-checks) and `python3 scripts/check_charging.py` for legal revisits and refill timing. Adapt the checks to the actual solver. Passing the bundled examples only validates those examples.

Test changes that would break each rule. Disable the visited check on a cyclic fixture, omit history from dominance, and interrupt before and after the first witness. Require a failing counterexample for each unsafe version. When an interruption leaves open work, report unknown and keep any verified incumbent separately. For randomized checks, record the seed and retain the smallest failing input.

## 5. Report results

Give the model, proof scope, validation counts, smallest failure or untested cases and reproducible command. For a solver run include the best verified cost and certified bound. For performance comparisons measure generation, oracle and index costs, proof count, memory and final objective against a simpler control at equal total CPU. Separate local improvements from downstream execution costs.
