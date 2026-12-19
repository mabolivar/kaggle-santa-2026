# L • Learn from student mistakes with DAgger and pairwise ranking

[Shared contract, owner goal and gates](2026-12-17-wave4-orchestration-plan.md) · [Original pilot](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7816982462) · [Replication](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7819589053) · [DAgger](https://imitation.readthedocs.io/en/latest/algorithms/dagger.html) · [Cost-to-go imitation](https://arxiv.org/abs/1406.5979)

> Build w4_rank as an opt-in policy for arithmetic actions, using T's exact decisions and J's deployable alternatives. Test whether querying states the student actually visits improves completed programs beyond static demonstrations. Start with fixtures. Wait for the shared intervention gate before real training.

## L1. Environment and controls

Inspect scripts/santa_dagger_pilot.py for collection and seed handling. The earlier pilot gave the learner two targets at four rounds with a heuristic expert. Preserve that experiment unchanged. Expose a variable-length masked set of ready arithmetic writes at each eligible decision. Use the same candidate pool and deterministic transition rules across policies given the same state. No injected oracle-only candidates at test time.

- Start with a small shared linear or two-layer action scorer. Features available before execution include normalized bit lengths, operator, exact divisibility, remaining target count, target hit, reuse opportunities in the offered plans and register pressure. Exclude IDs, provenance, future costs, teacher labels, hidden branches and winning-program hashes. Normalize on training parents only.
- Record chosen vs executed action and whether an expert was queried. Mask illegal choices. On exhausted pool, failure or step cap, return the common baseline fallback and count it. Revisit the pre-decision state of a mistake and query recovery from the successor separately. No future-state information in features.
- Implement toy smoke tests with synthetic labels first. Verify beta endpoints, aggregation across rounds, state hashes after student detours, action-order permutation, absent best action, all ties, empty mask and deterministic checkpoint reload. If the library assumes fixed discrete actions, implement the masked collection loop explicitly and regression-test against a two-action fixture.

## L2. Controlled comparison

| Arm | Roll-in and supervision | Question |
|---|---|---|
| H | Frozen heuristic on J pool | Does learning add value? |
| S | Fixed initial policy mixture each round, exact set-valued supervision | Static control |
| D | Current student mixture each round, same exact supervision | Effect of aggregation D minus S |
| R | Current student mixture, certified pairwise regret loss | Effect of cost-sensitive training R minus D |

Use the same initial demonstrations, initialization per seed, parents, allowed actions, beta schedule (1, 0.5, 0), teacher CPU ceilings, optimizer steps, decision caps and inference budget. S keeps the nonexpert roll-in policy frozen while its fitted model updates. Match query counts where feasible and report actual solved-label counts and costs. Preserve training data across iterations. Use identical held-out parents and three seeds. Do not claim independent sample size from repeated seeds.

1. Collect student-visited states each round. Query all eligible tiny states. On larger cases use a frozen uniform sample of eligible snapshots for the main comparison, with the same query budget per parent. Log skipped states and solve bias. A selective high-uncertainty query strategy is a later ablation.
2. S and D minimize negative log probability mass on the full certified optimal set. If no global optimum is offered, log a coverage miss. Withhold ambiguous labels. Train initially on one clearly identified scope. Keep physical, relaxed and local labels in separate runs or heads. Never present relaxed regret as physical loss.
3. For R compare only actions from the same state and scope with certified unequal costs. For Q(a) < Q(b), minimize min(5,Q(b)−Q(a)) × softplus(score(b)−score(a)). Average within each state, then across parents. Ties give no preference. Report all-tie fraction. This is a cost-sensitive ranking variant inspired by AggreVaTe. For attribution also fit an unweighted pairwise control on the same logged R data if budget permits. Otherwise explicitly leave loss form vs weighting unresolved.
4. First use greedy inference, no teacher calls. Test fixed-width beam guidance only if greedy improves downstream outcomes and charge inference overhead. No learned pruning in exact search.

## L3. Transfer and stop rules

Evaluate on unseen synthetic parents of increasing size, then frozen practice validation and the authorized descriptive screen. Report new state coverage, teacher solve rate, candidate recall, mean exact regret where defined, action disagreement, recovery after a forced mistake, invalid rates and full verified program lengths at equal cost. Compare a direct teacher repair on tractable cases. Hold the generator fixed when comparing S, D and R. Use a frozen extra-search control.

If policies choose identical actions, diagnose feature collisions, ties, candidate availability and action margins before attributing a null result. If ranking improves but lengths do not, report the objective mismatch. If D does not outperform S, report absence of support for aggregation in this setting. If R helps only on tiny domains, report the transfer failure. Never expand a training run based on accuracy alone.

Deliver scripts/w4_rank.py with collect, fit and evaluate modes, tests/test_w4_rank.py, frozen feature schema, checkpoints with hashes, per-round logs, a corrected trajectory and docs/plans/w4_rank-results.md. Report the combined portfolio opportunity without counting J's gains twice.
