# R2.1 • Locked implementation specification for rollout-supervised DAgger

**Decision.** Teach a ranker to choose between complete arithmetic plans at the first two builder decisions. At every queried state, branch from the identical prefix, let the unchanged builder finish and use the verified physical length as supervision. The policy collects its own successor states. This is DAgger-style dataset aggregation with sampled cost-to-go preferences. The teacher is a builder rollout. It supplies no proof of optimality. This diagnostic is separate from Wave 5's certified Pulse experiment.

This specification supersedes the R section of the [parallel plan](2026-12-17-wave5-parallel-rollout-ranking-and-sharing-plan.md). H stays unchanged. Only the owner can change the score target of 151,941 → ≤136,746. Do not edit the frozen Wave 5 run or substitute rollout labels for missing certificates.

## Read first • What the student decides

For a new unfrozen R run, R2.1 supersedes R2's sampled successor rule. If R or R2 has already frozen, preserve the frozen study unchanged. Implement this revision on fixtures only until separately dispatched. Keep the 1,200 CPU-s total ceiling and every Wave 5 and H boundary intact.

A decision is one choice of an ordered, legal block of arithmetic writes from the current menu, including the builder's block. The model does not choose a final program, a label, an individual target, or a new formula outside that menu. The first decision chooses how to start. The second chooses what to build next from the values actually produced. After that the builder finishes. The same 12 weights score both decisions and every puzzle. DAgger describes how the data are collected. Pairwise ranking describes how those weights are learned.

Every one of the nine training puzzles is revisited across three collection rounds if the initial gate passes. This is one shared opening pass plus two paired passes of S and D, or five logical episode starts per puzzle. An episode may branch into several completed programs. Repeating a deterministic calculation without changing its state, action or continuation provides no new counterfactual. Reuse its verified result. Changing the checkpoint can change the chosen plan, the next state and the appropriate correction. A training epoch over existing rows does not count as a new visit.

## 1. Scope and ownership

Use branch parallel/w5-rollout from [46f1a47](https://github.com/mabolivar/kaggle-santa-2026/tree/46f1a477c271db27ea21fa43ffcd9932d56b6846). Own src/santa/w5r_{features,collect,rank,policy}.py, scripts/w5r_run.py, tests/test_w5r_*.py and docs/plans/w5r_*. Leave w5_* and H untouched. One CPU thread, PYTHONHASHSEED=0, deterministic float64. No new services or GPU. All seeds below are fixed. The existing 1,200 CPU-s R ceiling includes tests and prior R work. No new allowance. Never pool results across protocol versions.

The pinned [current model](https://github.com/mabolivar/kaggle-santa-2026/blob/46f1a477c271db27ea21fa43ffcd9932d56b6846/src/santa/w5_learn.py) has 34 inputs, eight tanh units plus a linear skip and one score per plan. Keep it intact. R2.1 uses a deliberately small 12-coefficient ranker because there are only nine development parents. No model sweep, hidden layers, calibration, second-stage model or threshold search.

## 2. Split and deterministic menu

1. Read only parents.dev_split.fit in docs/plans/w5_manifest.json. From its 16 ordered IDs exclude practice_0058, practice_0106, practice_0038 for debug only. Within each original family take the last remaining ID in manifest order for an internal check. The other nine train. Assert 3/9/4 disjoint parents, all four families represented in checks. All prefixes, permutations and descendants inherit their parent's split. Never load dev_eval, validation, scored, fresh or reserved puzzles. Seal the four checks until both checkpoints and preprocessing are hashed.
2. Before new outcomes commit the literal ID lists, environment, code SHA, contract and config hashes, budgets and these formulas. Use the pinned w5_generate.GroupGenerator() with default arguments and w5_loop.checked_menu with menu_max=8, W = w5_contract. Do not use a stub, H's long plans or any teacher-injected candidate.
3. Rebuild every menu from the actual immutable W.State. Use the exact W.builder_step(state) as baseline. The pinned plan_id omits covers. Define action_id as SHA256([plan.plan_id,sorted(plan.covers)]) and use this action_id everywhere below that says plan_id, including hashes, cache and tie breaking. Require baseline identity including covers. Validate every plan with W.check_plan. Collapse exact duplicate transitions by ordered canonical writes AND sorted covers, keeping baseline first, otherwise the first duplicate in original generator order. Sort remaining entries by plan_id. Include all candidates in scoring, even when only a subset receives labels. Never use list position as a feature.
4. Use SHA256 over UTF-8 compact sorted-key JSON arrays for deterministic sampling. For a uniform draw without replacement order alternatives eligible for sampling by ascending digest of [0,round,parent,state_key,plan_id,"query"], then plan_id. Use the same keys in both arms, no arm-dependent randomness. Save actual sampled IDs. No outcome-based resampling.

## 3. The complete feature function

One row per eligible plan. Quantities below use only the known state and the hypothetical legal plan before execution. Let A be state.values, T the set of state.remaining, N=max(1,|T|), L=max(1,bit_length(limit)). W is the sequence of k≥1 writes in this paragraph. P is its set of produced values outside A, H=P∩T, U=P−T, B=A∪P. These are virtual values, never assume free physical registers.

R(X) contains each t in T obtainable in one legal operation from two operands in X. Allow equal operands, ordered subtraction and exact division, enforce positivity and limit. D = (R(B) − R(A)) − H. For u in U, D_u contains targets in D reachable with u as either operand and another operand in B. Count distinct targets, not witness operations. Precompute R(A) once per state, then enumerate only pairs touching P. A helper is shared when |D_u|≥2.

| Index | Name | Exact value |
|---|---|---|
| 0 | length | log1p(k) |
| 1 | direct | cardinality(H) / N |
| 2 | efficiency | cardinality(H) / k |
| 3 | setup | cardinality(U) / k |
| 4 | chained | fraction of writes using at least one result from a strictly earlier write in this plan |
| 5 | existing_reuse | operand positions in A minus starts, divided by 2k, counting repeats |
| 6 | size | mean bit_length(result) / L over all k writes |
| 7 | newly_reachable | cardinality(D) / N |
| 8 | best_helper | max cardinality(D_u) / N, zero if U empty |
| 9 | shared_helpers | count of u with cardinality(D_u)≥2 divided by max(1, cardinality(U)) |
| 10 | progress_cost | feature 0 × N / max(1, number of state.targets) |
| 11 | progress_reach | feature 7 × N / max(1, number of state.targets) |

For feature 5 use the count of operand positions whose value lies in the set difference between A and the starting values. Do not subtract a numeric starting-value count. Use natural logs. No plan kind, baseline flag, raw values, puzzle ID, hashes, generator order, future definitions, post-allocation information or teacher scores. State-only offsets cancel in a linear pairwise model, so progress enters through interactions.

For each menu compute x(a) = f(a) − f(baseline). On round-0 train menus only, use all nonbaseline candidates once per unique root. Set scale[j] to sqrt(mean(x[j]^2)) if ≥1e−6, else 1. Freeze this vector across rounds and arms. z = clip(x/scale, −5, 5) elementwise. Menu tensor shape is [m,12], 1≤m≤8. No padding required. The output is s(a)=z(a)·w, one real number per legal plan. No bias. Baseline score is identically zero. Scores are relative preferences, never predicted writes saved or probabilities.

**Golden feature test.** With A={1,10}, goals {13,17}, limit 20 and plan 2=1+1, 3=2+1, D={13}, not {13,17} because 10−3=7. Use goals {7,13} instead as the positive sharing case. Both are newly reachable through 3, direct=0, chained=0.5, newly_reachable=1, best_helper=1 and shared_helpers=0.5. Include both fixtures. This guards against using declared coverage as actual arithmetic reachability.

## 4. Exactly how to build the dataset

Every label is a counterfactual at one snapshot. For each queried a compute Qroll(s,a) by W.apply(s,a), W.Completion().complete on that successor unless terminal, then W.finish using the common allocator and check_program. Use the verified length of the whole program including the prefix. Never add k again. Keep committed length separately. If unused writes disappear, the replayed length wins. Store the witness or content-addressed file. Do not call the learned policy during teacher completion.

**Round 0, shared.** For each train parent query the root baseline and first min(2,m−1) alternatives from the frozen ordering. Student starts at zero, so chooses baseline. Cache each legal successor. Save the baseline's successor for the fixed arm. This gives at most 27 completed programs. Freeze preprocessing, build pairs, then fit w0. Require a strict verified improvement over baseline on at least two distinct train parents and a strictly worse alternative on at least two. Parents can contribute to both counts. If any root lacks a valid baseline, block fitting. If the sign gate is absent, publish the sign table and stop before fitting. Do not select parents by outcomes.

**Rounds 1 and 2, paired visits.** Start S and D with identical w0 and the shared round-0 dataset. Freeze each model for the entire round. For each round r in [1,2] and each of the same nine train parents in manifest order, restart from empty prefix. Run both arms separately. The following algorithm is mandatory.

1. At the root s, generate the full menu. Let b be baseline and p the arm's own previous checkpoint proposal under §6. Save all scores. Form the labelled root pair {b,c} where c=p if p differs from b. Otherwise c is the first hash-ordered nonbaseline alternative for this round. Thus the student proposal always receives a label. No alternative means singleton. Every labelled action branches from exactly s.
2. Compute verified Qroll(s,b) and Qroll(s,c). If p loses, this is a **prevention correction**, even if the student executes p. If p wins, it is reinforcement of a good decision. A tie is recorded. These labels must never influence the action executed during collection.
3. Choose the executed first plan e using only the frozen proposal and mix. S always executes b even while its shadow model proposes p. D executes b in round 1 when the first byte of SHA256([0,1,parent,"mix"]) is below 128, otherwise p. In round 2 D always executes p. This is a builder/student mixture. Store the requested proposal, mix and executed plan separately. Never inject an intentional mistake.
4. Apply e to s and regenerate the menu at that exact successor t. Score it with the same frozen checkpoint. Let b2 be the successor baseline and p2 the student proposal. Compare b2 against c2=p2 when p2 differs from b2, otherwise the first hash-ordered nonbaseline alternative at t. Execute the p2 branch and save its finished program as the student's second choice. The other branch is the rewind at t. A worse p2 creates a **second-decision correction**. Call this recovery after a mistake only when e was already shown inferior at s. A better continuation does not erase sunk cost. No label from a different prefix may be copied here.
5. Reuse Qroll(s,e) as Qroll(t,b2) only after asserting identical deterministic next builder action, continuation, state history, allocation and configuration. This equality follows because the completion of e starts with b2. Test it against an independent replay on fixtures. If equality fails, stop for a contract error. Thus the two labelled decisions need only three distinct full branches per arm before cache reuse. The two root branches use the builder continuation, never the student's second plan. The successor comparison separately measures the student's second choice.
6. For each decision depth independently retain paired S/D visits for updating only if both arms have a complete two-action comparison at that depth. Terminal, singleton, invalid, timed-out or missing comparisons are logged and excluded at that depth in both arms. A valid root comparison survives a missing successor. A tie is a complete comparison with zero strict pairs. Do not replace cases. Missing labels carry no preference. Never change a proposal based on the result of a query.

**Data and update.** For each completed comparison from the same snapshot, emit a preference for the shorter verified program. Store the two original feature vectors and winner-minus-loser vector. For each arm append the round's retained visits to its own previous dataset, including shared round 0. Refit from zero on the whole accumulated set per §5. Freeze w1 before collecting round 2. Fit w2 after round 2. No within-round updates. S fixes the executed root, but its own queried proposals can evolve. This tests student versus baseline state visitation under the same proposal-query rule, not a completely static label set. No change in visited states means no evidence for a distribution-shift benefit.

**Accounting.** Up to 27 shared initial completions plus 9 parents × 2 arms × 2 rounds × 3 distinct branches = 135 total before cross-visit cache hits. These are maxima, not a promise of full coverage under the CPU cap. With complete menus there are at most 27 initial strict pairs and 36 further pairs per arm. Count visits, distinct states, unique labelled pairs, repeated pairs, ties, wins, corrections, missing labels, CPU and cache hits separately. A repeated visit keeps its visit weight. The number of independent training puzzles remains nine. Cache only with identical full prefix, covers/recency, ordered action, parent, generator, continuation, allocator and config hashes. No caching by value set alone.

**Rows.** Save one JSONL record per visit with run, round, arm, split, parent, decision depth, policy hash, prefix, state and menu hashes, canonical action IDs including covers, writes, features, scores, proposed and executed first action, mix, successor key, queried actions and selection reason (baseline, proposal, hash challenger), lengths, ties, preferred action, correction flag, retention or exclusion reason, witness hashes, CPU, errors and cache provenance. For the second decision identify both executed branches and p2. Keep unqueried plans unlabelled. Record deterministic selection vs sampled alternatives separately. Only the hash sample among m−1 alternatives has nominal probability min(1,q/(m−1)) for quota q. Never impute a loss to an unqueried plan. No cross-state, mixed-scope or certified labels in this experiment.

### Mandatory worked fixture, illustrative menus and continuations

Starts {1}, targets {3,5,10,20}, limit 20. Supply deterministic fixture menus and scripted completions. Do not require the production builder to generate these exact plans. Replay all programs. In this example D chooses C then Y.

| Branch | Opening | Subsequent arithmetic in order | Physical length |
|---|---|---|---:|
| B | 2=1+1, 3=2+1 | 5=3+2, 10=5+5, 20=10+10 | 5 |
| C then X | 2=1+1, 4=2+2 | 3=2+1, 5=4+1, 10=5+5, 20=10+10 | 6 |
| C then Y | 2=1+1, 4=2+2 | 8=4+4, 10=8+2, 3=2+1, 5=4+1, 20=10+10 | 7 |

At s the comparison is B over C (5 vs 6). At t after C, X means the next two writes producing 3 and 5, Y the next two producing 8 and 10. The comparison is X over Y (6 vs 7). Both choices are corrected. Never compare B and Y as siblings. For each row d=z(winner)−z(loser). At zero weights one unregularized single-pair gradient step moves w by 0.003 × d/2. This raises the winner's relative score when d is nonzero. In the real fit gradients are averaged and regularized. Log zero-difference feature collisions. The model learns shared feature weights rather than a lookup table of puzzle solutions. Success is measured by decisions and replayed lengths on unseen internal checks.

## 5. Fit and checkpoint

For each strict pair (winner, loser), d = z(winner) − z(loser). Loss = mean over parents of mean over visits of mean over strict pairs of logaddexp(0, −w·d), plus 0.05 × sum(w²). Omit visits with no strict pairs and parents with no informative visits from these means only. No margin weighting, importance weighting or teacher-confidence weighting. The sample defines the estimand. Fit float64, 400 deterministic full-batch gradient steps from zero with step size 0.003. Gradient per pair = −d / (1 + exp(w·d)), evaluated stably, plus 0.1w once after averaging. Sort by parent, round, step and plan IDs. Assert finite values and nonincreasing objective up to 1e−10. No early stopping or check-set tuning. Zero informative pairs blocks the fit.

Save ordered feature names, formula version, scale, w, rounds, data and config hashes, objective history and code SHA. Serialize coefficients losslessly. Reload must reproduce scores to absolute tolerance 1e−12 and identical choices. This deterministic fit has one checkpoint per round per arm. Seeds 0/1/2 apply only to the stochastic control.

## 6. Deployment and evaluation

At the root and immediately following decision only, independently recompute the full menu and z, choose the highest score strictly above 1e−12, break nonbaseline ties within 1e−12 of maximum by smallest plan_id. Otherwise choose baseline. Terminal ends the episode. With invalid features or incompatible checkpoint fall back to baseline and log the error. After the second commitment, finish with unchanged builder, allocate and verify. No teacher, Pulse, reranking rollouts or local search online. If the learned program fails, retain the preverified control and count failure. Store each decision's raw features, score and 12 contributions w[j]z[j] for audit.

Run once on the four internal checks after freeze. Compare B unchanged, U uniform among legal plans including baseline at both decisions, S2 static, D2 aggregated and D-root (D2 at root only, unchanged builder thereafter). For U take the smallest SHA256([seed,parent,step,plan_id,"uniform"]) with seeds 0/1/2, report their mean, never best of three. All deterministic arms run once. Same pinned builder is deterministic, so repeating identical restarts cannot improve B. No teacher labels on checks. Primary comparison D2 vs B, attribution D2 vs S2 and D2 vs D-root. Report the paired raw replay lengths first, then losses, ties, failures and retained min(B,arm). No claims about aggregation without changed training states and a gain over S2.

Budget in CPU-s including cold starts and failures. Up to 60 for fixtures and manifest, 780 for training collection and fitting, 300 for checks, 60 for replay audit and reporting. Per teacher completion cap 15 CPU-s. Per online run cap 10 CPU-s including generation, features, allocation and verification. Use independent per-process CPU accounting with cold starts charged. No extra runs, cap extensions or budget transfer. If a phase reaches its ceiling, publish partial counts and skip downstream claims. Missing parent coverage blocks advancement. Do not spend the check reserve on training. Report any mismatch between these limits and the actual costs as a feasibility result.

## 7. Required tests and implementation handoff

- Golden cases in §3, duplicate plans, operand order, exact division, positivity, value limits, empty/terminal handling, menu permutation, 1/8 candidates, unknowns, all ties, zero-feature scale, nonfinite input and baseline score zero.
- Test that the chosen plan changes the next menu, labels use identical snapshots within pairs, rewind leaves parent unchanged, dropped writes affect Qroll, cache keys distinguish equal value sets with different histories, both student proposals always receive queries, duplicate root costs are reused correctly, arm dropout is paired and held-out rows cannot enter fitting.
- Verify analytic gradient by finite differences, winner sign on a single pair, count normalization under duplicated pairs, no inference-time teacher calls, deterministic restore and checked full-program fallback.
- Implement scripts/w5r_run.py with freeze, fixtures, collect-fit, check and report subcommands using one immutable manifest. Publish commands and SHAs, example traces including a recovery if observed, stage costs, coverage by family and action, per-parent table and coefficients with a worked decomposition. Report implementation blockers as blockers. Do not change features, gates, loss, seeds or training distributions to rescue results.
- R2 can advance to a proposed independent study only if D2 beats B on at least two checks, aggregate raw savings remain positive after removing the largest win, and all four comparisons replay without errors. A separate aggregation claim also requires D2 beating S2 overall on changed-state evidence. Otherwise distinguish better candidates from better selection and recovery. No 1,000-puzzle extrapolation, merge, deployment or additional run.
