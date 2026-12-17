# U3 pulse_slack — resource bounds from projected demands: results

Plan: `docs/plans/2026-12-17-feat-parallel-pulse-research-plan.md`, section "U3. Resource bounds from projected
demands". Branch `pulse/u3-slack`, base a55465e (solver baseline 93a4bc5). Everything is opt-in. No core file,
default, shared log or submission was changed.

## Summary

**Decision: defer U3.** The projection rule and the slack identity are proved, and every cut is correct
(330,665 cuts checked against independent BFS, 0 discrepancies). No variant pays for itself against the strongest
existing control.

- **Zero-slack closure cut: a gain over `join2_bound` that a larger join subsumes.**
  - At s = 0 the projection Q = D is a single zero-helper closure.
  - On top of `join2_bound` it gives −41% expansions and −11.5% CPU: 7,818 against 6,918 decisions per CPU second
    (locked, min of 9).
  - But it is the existing join bound's own query (Q = D, k = s) asked at left > join. Raising the existing join is the
    matched control, and it wins by far, with the zero cut adding nothing on top:

    | control | decisions per CPU second (locked) | zero cuts on top |
    |---|---:|---:|
    | `join3_bound` | 13,970 | 0 (CPU +15%) |
    | `join4_bound` | 21,980 | 0 (CPU +21%) |

  - On the tiny suite, then, the gain is a retuning of the join budget, not a new bound.
- **Oracle projections at s = 1, 2 (singletons and pairs) do not pay.**
  - They remove up to 71% of expansions and 92% of calls.
  - They cost 1.4–1.8 s of oracle CPU, so total CPU rises 69–120% against the same base (77–87% on top of the zero
    cut), even with exact-context reuse.
- **Real repair queries (diagnostic).**
  - Sample: 288 frozen window-repair queries from v18 on the dev30 manifest.
  - Singleton projections prove 108 of the 285 windows that the full oracle proves.
  - On those 108 they cost the same CPU as the full oracle (1.25 s against 1.24 s).
  - They waste 2.5 s on the misses and prove none of the 3 windows the full oracle leaves unknown.
- **Result categories:**
  - verified solution quality: none (no program changes; no score claim);
  - exact proof capability: none;
  - computational efficiency: none beyond what retuning the existing join gives.
- **Side finding for U6, tiny suite only.**
  - `exact_search(order, join=4, bound)` decides 21,980 cases per CPU second.
  - That is 3.2× `join2_bound` and above M11 `bidir_exact` with bridges (12,325/s, measured in a different run).
  - On these instances (≤ 3 targets, limit 10), a join of 4 is close to solving the case with the forward U2 oracle
    directly, so this does not transfer to real proofs by itself.

## 1. Branch, commits, commands

Commits on `pulse/u3-slack` (pushed): 8ef007c (hook, tests, driver), 958a3bf (repair screen), 12698bd (results draft and data), and the final commit that adds the join controls and this text (the branch head). Code:

- `src/santa/pulse_slack.py`: `SlackIndex`, a hook into `exact_search`'s existing `index=` protocol; `ProjectionCache`;
  `slack_step`; `project_query`; and the `ARMS` table.
- `scripts/pulse_slack.py`: the `tiny`, `caps` and `repair` subcommands.
- `tests/test_pulse_slack.py`: 14 tests, about 8 s.

No core patch was needed. `exact_search` already calls `index.dominated(D, left)` on every state, after its cardinality,
elementarity and memo checks, and treats a non-None return as a clean cut. So the search order, recipes, joins, memo and
caps are `exact_search`'s own.

Gate: with the hook passing through, the expansion counts equal the documented controls exactly:
- `ordered` 64,479 and `join2_bound` 17,540;
- with M10, 58,045 and 14,927.

```bash
cd /home/user/wt/u3
PYTHONPATH=src python3 -m unittest tests.test_pulse_slack                      # 14 tests
# correctness + cut verification + timing (all 18 arms, min of 5 passes)
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_slack.py tiny --repeat 5 --verify-cuts
# timing confirmation (min of 9)
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_slack.py tiny --repeat 9 --tag _confirm \
  --arms join2_bound join2_bound_acct join2_bound_zero join2_bound_dom join2_bound_dom_zero ordered ordered_zero ordered_dom
# matched control: larger join budgets (min of 5)
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_slack.py tiny --repeat 5 --tag _joinctl_locked \
  --arms join2_bound join2_bound_zero join3_bound join3_bound_zero join4_bound join4_bound_zero join2_bound_dom
# deterministic node-cap sweep (counts only; development cores)
taskset -c 0-2 env PYTHONPATH=src python3 scripts/pulse_slack.py caps --caps 25 50 100 200 400 --arms ordered ordered_proj \
  ordered_proj_reuse ordered_zero ordered_zero_proj_reuse ordered_dom ordered_dom_zero join2_bound join2_bound_proj \
  join2_bound_proj_reuse join2_bound_zero join2_bound_zero_proj_reuse join2_bound_dom join2_bound_dom_zero
# real repair queries (frozen sample, 0.5 s wall per query and arm), diagnostic
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_slack.py repair --per-id 8 --cap 0.5 --qmax 1 --tag _q1
```

## 2. Configuration and raw results

**Manifest.** `/home/user/wt/manifest.json`: base a55465e, seed 0, puzzles.csv sha256 b0c70d84…, v18.csv sha256
9df5e8b6…, dev30.csv sha256 9807ee7a…, all 37 dev30 IDs. Hardware: 4 vCPU, shared container. Timed runs used core 3
under `bench.lock`.

**Tiny suite.** 5,430 cases: starts of size 1–2 from 1..10, 1–3 targets, limit 10, cap 10 − |S|.
- CPU is `process_time`, the minimum over the passes, with arms interleaved per pass.
- The reuse cache lives for one `exact_search` call, so there is no warm cache across cases or passes.

**Raw rows.** Gitignored, under `submissions/pulse_slack/`:

| file | sha256 |
|---|---|
| `tiny_cases.jsonl` (per case × arm; 18 MB, not committed) | 458df88218c8c72a3e4e6c5e84b7840aed75ea37cc2f6c84cbaef4d559f8ffa7 |
| `tiny_cases_confirm.jsonl` (8 MB, not committed) | 21a9d821e07e8c004739a52eec4ee6e384dce06830277b0ad3eb671fdd98b0f2 |
| `repair_sample_q1.jsonl` (the frozen query sample) | 0b240220d66719758b77dd0927675f47c043e71fa392d2d13fc85d343d30828a |
| `repair_rows_q1.jsonl` | 09e040addf0df72aadf46c6dfaa31971efd824ee628a2d371e8c6c54b1d08233 |
| `tiny_cases_joinctl_locked.jsonl` (not committed) | 8398182e0f25d101ba2bb188882b2afdac7d215366035e24d18b9a1fc6b5a3f5 |
| `caps.json` | a63ffdc6bd604c742b7dde68dd233c40d4d6e9312b367b46e1a3f05043ab3d25 |
| `tiny_summary.json` | a3f77ec621bd0646a83ecce1afce9c6bffc6091c78e9e8456bd2f7dd427de13f |
| `tiny_summary_confirm.json` | 98ea9066e7bf87a4d430b87595f438757fdfbcb888d7059fd55db48d87d2df24 |
| `tiny_summary_joinctl_locked.json` | 4ad11e3de52562f9d27cec4ed3723012df4c134a00c6c6a3cb41d23bada948f9 |
| `repair_summary_q1.json` | 8bd12a864f8fefb1fb4d655f8a1d3dbfd0ee6c10f42638a1063a0a6c75605ed1 |

The summaries (`tiny_summary*.json`, `caps.json`, `repair_summary_*.json`) and the repair sample and rows are committed
under `docs/plans/pulse_slack-data/`.

## 3. Proofs

**Slack identity.**
- A reverse state (D, b) asks whether some program from S holds every value of D within b writes. D is disjoint from S.
  Let s = b − |D|.
- An arc removes a last write v ∈ D with recipe v = x op y. Its predecessor is D' = (D ∖ {v}) ∪ ({x, y} ∖ S) at b − 1.
- Let f = |{x, y} ∖ S ∖ (D ∖ {v})|. Then D' is the disjoint union of D ∖ {v} and those f new operands, so
  |D'| = |D| − 1 + f and s' = (b − 1) − |D'| = s − f.
- The special cases:
  - a repeated operand counts once;
  - an operand equal to v counts, because v ∉ D ∖ {v} (for example v = v · 1);
  - operands in S or in D ∖ {v} count 0.
- s' < 0 is exactly the existing cut |D'| > b − 1. So accounting alone changes no cut, which the `_acct` arms confirm:
  identical expansions and calls.
- Tested on every reverse arc of every tiny state (more than 10^4 arcs), plus named cases for f = 0, 1, 2, a repeated
  operand, an operand equal to v, an operand v with the other operand in S, zero slack and negative slack.

**Projection soundness.**
- Let P be a program from S that produces D within b writes.
  - Each value of D ∖ S is written at least once.
  - At most b − |D| = s writes produce values outside S ∪ D, whatever the order or repetition.
- Fix a nonempty Q ⊆ D and treat D ∖ Q as additional starts. Then P, with the writes of D ∖ Q removed, is still a valid
  derivation from S ∪ (D ∖ Q): every operand is held, because granted values are held from the start. It produces Q and
  pays only for values outside S ∪ D, at most s of them.
- `decide(Query(starts=S ∪ (D ∖ Q), free=Q, goals=Q), k=s)` counts as paid exactly the results outside `free`, so it
  must answer feasible. Its closure only adds free values, which never hurts in the unlimited-retention relaxation.
- Therefore a complete INFEASIBLE answer excludes (D, b) for every path. The cut is clean and may be memoised.
  - An UNKNOWN answer (interrupted) never cuts.
  - Several projections combine by maximum, meaning any certified miss cuts.
  - Sums are unsafe. The test finds tiny D = {a, b} whose two granted projections need ha + hb > h(D) helpers, while
    max(ha, hb) ≤ h(D) holds on every case.

**Zero-slack closure.**
- At s = 0 the strongest projection is Q = D with k = 0, which is the zero-helper closure `close(S, D, limit)` that
  `decide` runs at k = 0.
- It is exact for the state: a program of |D| writes writes only D values, each from earlier values, which is precisely
  what the closure saturates.
- So no smaller projection can add a cut at s = 0. On `join2_bound` it is skipped when left ≤ 2, where the existing join
  bound already asks the same query.

**Reuse.**
- The key is (model, limit, starts, granted, free, goals).
- A complete INFEASIBLE answer at k, or the `exhausted` budgets of a feasible run, excludes every allowance ≤ k.
  A query at k' ≤ k is rounded up to the stored failure.
- A feasible witness with h paid helpers answers every allowance ≥ h.
- Unknown answers are never stored. No answer crosses keys: a pair failure never answers a singleton, a changed grant or
  another limit. This is tested with the {2} → {1, 4} converse, where each singleton is feasible at k = 0.

## 4. Correctness validation

- **Independent reference.** `tests/pulse_reference.relaxed_helpers`, a BFS over closed sets that does not use
  `santa.arithmetic`.
- **Answers.** Every arm (18) on all 5,430 cases gives the BFS optimum, and every witness replays with
  `replay_recipes`.
- **Cuts.** With `--verify-cuts`, every one of the **330,665 logged cuts** over all arms was checked for two things:
  - (a) the cut state D needs more than `left` writes from S;
  - (b) the projection Q needs more than s helpers from S ∪ (D ∖ Q).
  - Result: **0 discrepancies**.
- **Oracle.** `decide` on projected queries matches the BFS at k = 0, 1, 2 for every |Q| ≤ 3 on six fixtures.
- **Projection screen.** `project_query` proofs were checked against the BFS on every tiny helper query with |S| = 1,
  |G| = 2–3 and k = 0, 1 (a unit test). On the real sample its verdicts were compared with `decide`, which is the same
  oracle and therefore not an independent check.
- **Interrupts.** Interrupted searches return status `unknown`, both in the unit test and in the caps sweep: 0 wrong
  answers among the decided ones.
- **Real repair screen.** The projection screen's verdict was compared with the full oracle on every query where both
  completed: **0 discrepancies**. Every feasible witness replays.

## 5. Aggregate tables

### Tiny ablation (locked core 3; CPU = min of 5 passes; confirmation = min of 9)

| arm | expanded | calls | extra cuts | oracle calls / closures | proj CPU s | CPU s | CPU s (confirm) | decisions / CPU s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ordered (base) | 64,479 | 979,691 | — | — | — | 1.205 | 1.160 | 4,682 |
| ordered + accounting | 64,479 | 979,691 | 0 | — | — | 1.448 | — | 3,750 |
| ordered + projections (s ≤ 2, \|Q\| ≤ 2) | 18,753 | 80,409 | 38,070 | 121,790 | 1.759 | 2.073 | — | 2,619 |
| ordered + projections + reuse | 18,753 | 80,409 | 38,070 | 84,034 | 1.358 | 2.032 | — | 2,672 |
| **ordered + zero closure** | 22,918 | 140,350 | 56,817 | 67,362 cl. | 0.217 | **0.756** | **0.779** | **6,966** |
| ordered + zero + projections + reuse | 18,203 | 62,439 | 35,883 | 31,301 + 40,343 cl. | 0.919 | 1.411 | — | 3,848 |
| ordered + M10 dominance | 58,045 | 815,055 | 9,737 | — | — | 1.173 | 1.125 | 4,827 |
| ordered + M10 + zero | 22,774 | 137,154 | 15,294 M10 + 40,906 | 51,451 cl. | 0.251 | 0.812 | — | 6,686 |
| join2_bound (base) | 17,540 | 336,125 | — | — | — | 0.828 | 0.785 | 6,918 |
| join2_bound + accounting | 17,540 | 336,125 | 0 | — | — | 0.902 | 0.835 | 6,503 |
| join2_bound + projections | 8,045 | 61,697 | 23,586 | 92,760 | 1.400 | 1.818 | — | 2,986 |
| join2_bound + projections + reuse | 8,045 | 61,697 | 23,586 | 66,455 | 1.356 | 1.644 | — | 3,302 |
| **join2_bound + zero closure** | **10,393** | 104,070 | 10,397 | 11,978 cl. | 0.064 | **0.715** | **0.695** | **7,818** |
| join2_bound + zero + projections | 7,495 | 43,727 | 10,974 | 34,998 + 8,324 cl. | 0.861 | 1.306 | — | 4,159 |
| join2_bound + zero + projections + reuse | 7,495 | 43,727 | 10,974 | 28,428 + 8,324 cl. | 0.888 | 1.266 | — | 4,290 |
| join2_bound + M10 dominance | 14,927 | 252,142 | 9,737 | — | — | 0.765 | 0.782 | 6,942 |
| join2_bound + M10 + zero | 10,249 | 100,874 | 11,932 M10 + 5,519 | 7,100 cl. | 0.054 | 0.744 | 0.739 | 7,348 |

The decisions per CPU second use the confirmation CPU where it exists, and the first run otherwise.

**Cuts by projection (join2_bound + projections).**

| | s = 0 | s = 1 | s = 2 |
|---|---:|---:|---:|
| singletons | 17,724 | 1,323 | 113 |
| pairs | 1,631 | 2,743 | 52 |

With s = 0 handled by the closure, s = 1, 2 add 4,231 cuts for 34,998 oracle calls. Reuse answers 28% of the
projection queries in `join2_bound_proj_reuse` (10,789 failures and 15,516 successes reused; 19% after the zero cut)
but saves almost no CPU. The calls it saves are the
cheap ones, and each lookup costs a key build.

Reference, not an arm of this ablation: M11 `bidir_exact` with bridges decides 12,325 cases per CPU second on the same
suite (pulse-progress §11.1). The zero cut improves the iterative-deepening engine but does not overtake the layered
bidirectional engine on tiny cases.

### Deterministic node-cap sweep (decided cases out of 5,430; caps charge exact_search calls + oracle nodes + closures)

| arm | 25 | 50 | 100 | 200 | 400 |
|---|---:|---:|---:|---:|---:|
| ordered | 1,208 | 2,202 | 3,193 | 4,012 | 4,751 |
| ordered_zero | 3,520 | 4,320 | 4,968 | 5,294 | 5,408 |
| ordered_zero_proj_reuse | 3,546 | 4,756 | 5,327 | 5,418 | 5,430 |
| join2_bound | 3,132 | 4,297 | 4,880 | 4,950 | 5,165 |
| join2_bound_dom | 3,132 | 4,298 | 4,925 | 5,124 | 5,310 |
| join2_bound_zero | 4,170 | 4,827 | 5,143 | 5,367 | 5,417 |
| join2_bound_proj_reuse | 4,273 | 5,068 | 5,306 | 5,412 | 5,430 |
| join2_bound_zero_proj_reuse | 4,436 | 5,080 | 5,387 | 5,422 | 5,430 |

- Node caps understate oracle cost. One `decide` node at level 1 or 2 is much more than one reverse call, so the
  projection arms look better here than in CPU. The CPU table is the decision basis.
- Every decided answer equals BFS. All tiny cases are feasible, so "decided" means a certified optimum length.

### Matched control: larger join budgets (locked core 3, min of 5)

| arm | expanded | calls | zero cuts | CPU s | decisions / CPU s |
|---|---:|---:|---:|---:|---:|
| join2_bound | 17,540 | 336,125 | — | 0.804 | 6,750 |
| join2_bound + zero closure | 10,393 | 104,070 | 10,397 | 0.717 | 7,568 |
| join2_bound + M10 dominance | 14,927 | 252,142 | — | 0.766 | 7,089 |
| **join3_bound** | 3,196 | 32,301 | — | **0.389** | **13,970** |
| join3_bound + zero closure | 3,196 | 32,301 | 0 | 0.446 | 12,183 |
| **join4_bound** | 348 | 10,259 | — | **0.247** | **21,980** |
| join4_bound + zero closure | 348 | 10,259 | 0 | 0.300 | 18,105 |

- With join ≥ 3, every zero-slack state that the closure would test is already decided by the join (with a witness) or
  by the bound. The zero cut finds nothing and only adds hook overhead.
- Every answer matches BFS (0 discrepancies).
- The zero cut would matter only where |D| exceeds the affordable join, which these tiny cases never exercise.

### Real window-repair queries (frozen sample, diagnostic)

This screen was run although oracle projections had already failed the plan's "correct and cheaper" gate on the tiny
suite. Read it as a diagnostic of the hit rate on real queries, not as a gated step.

- **Sample.** For each of the 37 dev30 manifest IDs and its v18 program: every window `pulse_repair.improve` would ask
  (sizes 2..24, allowance k = w − 1 − B ∈ {0, 1, 2}, schedulable exits), then 8 drawn with seed 0. That gives
  288 queries, with |G| median 6 and maximum 21.
- **Coverage.** 36 IDs contribute queries. `scored_0061`, a 4-instruction program, has no window with k ≥ 0.
- **Cap.** The cap is 0.5 s of wall time per query and arm on the isolated core. This is a query-level screen, not the
  brief's 2 CPU-s per ID: the largest per-ID sum is 1.34 CPU-s for full decide, 0.29 for the screen and 1.51 for the
  screen then full, so no ID exceeds 2 CPU-s in any arm. Per-query overruns past 0.5 s: 1 full decide (0.502 s) and 4
  screen-then-full (≤ 0.524 s).
- **Arms.** Each arm gets 0.5 s per query on core 3:
  - full `decide` (the control);
  - the projection screen alone (Q ≠ G, sorted, |Q| ≤ qmax);
  - the screen followed by full `decide` within the same total cap.

| qmax | arm | proved (infeasible) | unknown | open | CPU s |
|---|---|---:|---:|---:|---:|
| — | full decide (control) | 285 (k0 104, k1 92, k2 89) | 3 | — | 15.76 |
| 1 | screen alone | 108 (k0 77, k1 23, k2 8) | 0 | 180 | 3.74 |
| 1 | screen then full | 283 | 5 | — | 17.93 |

On the 108 windows the singleton screen proves, its CPU equals the full oracle's (1.248 s against 1.244 s). Grants make
the projections nearly as hard as the full query once k ≥ 1, and at k = 0 both are a single closure. The screen proves
none of the 3 windows the control leaves unknown, and it costs 2.5 s on the misses. Screening first therefore loses two
proofs and 14% CPU at an equal cap. There were no feasible windows (v18 is locally optimal at these k), so no program
changed.

**Worst counterexample.** For the oracle projection arms, `join2_bound_proj` spends 1.40 s in the oracle to remove 9,495
expansions, against the base's total of 0.83 s. On the real side, `scored_0578` window [13, 36) at k = 2 with |G| = 20
stays unknown in all three arms: the screen finds every singleton feasible, and the full oracle times out.

## 6. Result categories

1. **Verified solution quality:** none. No arm changes a program; there is no score claim.
2. **Exact proof capability:** none at real scale. On the tiny suite every arm decides every case without caps. Under
   node caps the projection arms decide more cases, but that proxy undercharges the oracle. On real repair queries
   projections add 0 proofs.
3. **Computational efficiency:** none against the matched control.
   - The zero-slack closure cut speeds up `join2_bound` (−11.5% CPU, −41% expansions, −69% calls) and `ordered`
     (−33% to −37% CPU).
   - But `join3_bound` alone is 1.8× faster than `join2_bound` + zero, and `join4_bound` 3.2× faster.
   - The zero cut adds 0 cuts on either and costs 15–21% hook overhead.
   - Slack accounting alone costs 6–20% CPU in hook overhead and cuts nothing, as the identity predicts.
4. **Negative results and likely explanations:**
   - **Oracle projections at s ≥ 1.** Each `decide` call costs about 10–15 µs of Python (Query validation, closure,
     recipe enumeration, Decision), against about 2 µs per reverse call. A cut must save more than about 5 calls to
     pay; most s ≥ 1 cuts remove a subtree that the cardinality bound plus memo would kill in a few calls anyway.
   - **Reuse.** Exact-context reuse hits 28%, but it mostly skips cheap feasible singletons. The cache lived for one
     search call only. Reuse across queries with the same S (for example across budgets of a repair scan) is untested.
   - **Zero closure.** It re-asks the join bound's query at a larger `left`. A larger join asks the same query earlier,
     with a witness on success, so the "new" bound is a join-budget retuning on this suite.
   - **Real repair queries.** Granting D ∖ Q makes a projection nearly as informative and as expensive as the full query
     when it fails, and uninformative (open) when the obstruction is joint. 62% (177 of 285) of the proved windows need the joint
     query.

## 7. Recommendation

- **Defer U3 as a whole.** All projection variants are correct, but none pays for itself against the strongest matched
  control. That is the plan's stop condition.
  - The zero-slack closure cut is subsumed on tiny cases by a larger existing join.
  - Oracle projections at s ≥ 1 cost more CPU than they save at both scales.
  - Repair-window projections produce a hit rate without savings.
- **Keep as an opt-in research hook only:** `SlackIndex` plugs into `exact_search(index=...)` with no core change, plus
  the slack identity and projection tests, for future reverse-engine work.
- **Carry-forward rule (U6):** U3 completes no more certified decisions at fixed cost, and does not complete the same
  decisions faster than the best matched control. Do not carry it forward.
- **Next steps, if exact-engine work resumes:**
  1. The join budget is the real lever on tiny cases. Re-measure `join` 3–4 for `exact_search` on small real proof
     queries before any new bound. A larger join may not scale, because U2 with more helpers is expensive.
  2. Test the zero cut only where |D| routinely exceeds the affordable join, for example deep reverse states of real
     puzzles.
  3. Store hook cuts in the failure memo; today `exact_search` does not memoise them.
