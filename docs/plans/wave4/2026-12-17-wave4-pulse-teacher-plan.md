# T • Exact Pulse as a correction teacher

[Shared contract, owner goal and gates](2026-12-17-wave4-orchestration-plan.md) · [Solver](https://github.com/mabolivar/kaggle-santa-2026/blob/2040f59fc6aca5abbece4ebcf3d24f6c7834238f/src/santa/bidir_pulse.py)

> Implement w4_teacher as an opt-in label service. Take arbitrary student snapshots, including mistakes, and return justified alternatives, ties and costs. Demonstrate a complete correction and explicitly delimit what was proved. Send labels to L and witnesses to J. Do not train or change defaults.

## T1. Prove the interface on tiny instances

- Reuse src/santa/bidir_pulse.py bidir_exact(starts, goals, limit, cap, limits=...) and inspect its stopping paths. Wrap with explicit status. The search minimizes relaxed writes with reusable available values. Audit the existing tiny suite of 5,430 cases against independent brute force for root optima. Add exhaustive reachable-state and forced-first-action comparisons on a smaller frozen domain (positive limits through 8, starts {1}, one or two goals, feasible distinct sets). Include student detours absent from optimal demonstrations.
- Use breadth-first search on value sets as the independent relaxed reference. For a tiny register-limited reference enumerate ordered physical registers plus seen goals and enforce boundary constraints. Verify exact division, positivity, value limits, same-register inputs, noncommutative order, overwrites, target seen then lost, and no remaining goals.
- Enumerate all legal next writes on tiny cases. For each s solve V(s), apply a forced legal action a, then solve V(next). With unit costs Q(s,a) = 1 + V(next), regret = Q − V(s). Keep all minimizers. If an optimal successor is absent in the offered set, record a generator miss. Never silently add the expert action at inference. With complete actions require min Q = V at nonterminal feasible states.

## T2. Exactness boundaries

| Scope | Permitted claim |
|---|---|
| Full relaxed residual | Optimal for monotone available values if search certifies it |
| Physical residual | Exact if a legal replay attains a valid matching lower bound for that same objective or an exhaustive physical search proves it |
| Fixed window | Conditional on entry state, already-seen goals, required outputs and suffix boundary |
| Restricted candidate pool | Best among enumerated alternatives only |

Keep separate scope and status fields. Use EXACT, BOUNDED, INFEASIBLE_PROVEN, UNKNOWN. A clean failed cap gives a lower bound above that cap, not global impossibility. An interrupted call gives no new proof. A verified witness supplies an upper bound. Never treat a helper count, heuristic rollout or relaxed optimum alone as physical regret. Ensure relaxed projections include all legal physical possibilities before claiming a lower bound. A fixed prefix is sunk cost.

- For a physical action update registers before projecting its successor. For a relaxed action retain all values. Do not compare costs across scopes. If V or Q is unresolved, withhold exact regret. Only export a separate certified preference when U(a) < L(b) in the same scope. Preserve ties, censored states and CPU.
- Cache by objective, state, boundary, legal actions where restricted, value limit, forced action, cap and solver version. Reuse only logically valid certificates. Test cancellation, stale cache, changed limits, incomplete enumeration and corrupt witnesses. Counters must distinguish unavailable from disproven.
- Start queries with the known incumbent as cap for state optimization. A forced bad action may need a larger cap. If capped, report its interval. Impose outer process limits on expensive enumeration and count aborted attempts.

## T3. Correct the decision before the mistake

1. Generate tiny optimal demonstrations. Collect additional trajectories from a deterministic baseline and a perturbed student that sometimes chooses a legal non-best action. Preserve every prefix, including snapshots immediately before a divergence. Split by parent before collection.
2. Ask for best recovery from the current state and independently rewind to the pre-action snapshot to compare the chosen action with siblings. Log the first certified positive regret and ties. A forced detour that returns to an optimal trajectory should still incur its wasted write.
3. On practice train use J's bounded interface. Try short suffixes first, then internal windows. Keep live-outs and target obligations. Reconstruct the whole program, run check_program and compare against the untouched control. Compare local regret with actual end-to-end saving and report sign agreement. Do not add per-step regrets as independent portfolio savings.
4. Stratify solve rate, median/p95 CPU, optimal-action recall, strict error rate and regret mass by size, scope and collection policy. Report unresolved counts with all attempts as denominator. If realistic states time out, reduce the subproblem or change query selection. Keep failures visible.

## Deliverables and gate

Provide scripts/w4_teacher.py with fixture, audit, label and intervene modes, tests/test_w4_teacher.py, machine-readable records, saved witnesses and docs/plans/w4_teacher-results.md. Test exact labels against brute force with zero discrepancies. Any false certificate blocks export. Release tiny fixtures to L early. Release a separately versioned real-state dataset only after replay and scope checks. If optimal alternatives rarely appear in the pool, send missing recipes to J as training diagnostics only. If alternatives exist but fail physically, report the boundary or objective mismatch. End with evidence about the 15,195-instruction goal.
