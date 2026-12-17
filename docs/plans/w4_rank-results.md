# w4_rank results (L: DAgger and pairwise ranking)

Branch `wave4/learning`, stem `w4_rank`, manifest_hash `a15d13346d09a76e`, contract v1. Python venv `/home/user/wt3/venv-santa_dagger_pilot` (torch is not used; the scorer is numpy).

## Phase 1: environment, fixtures and smoke tests (no real training)

**Outcome-blind note.** Frozen in commit b87c0b2 before any result: beta 1/0.5/0, the feature schema, set-valued NLL, regret cap 5, tie rule, S's frozen roll-in. Known beforehand: the contract fixture and the earlier pilot's collector semantics. The synthetic run below is a pipeline check on tiny synthetic labels. It is **not evidence** about S, D or R and no tuning followed it. No practice, scored or v19b data was read. T's tiny-fixture label release has not arrived, so the S/D/R pipeline was exercised on my own synthetic relaxed labels only.

### What exists
- `src/santa/w4_rank.py`: `ArithEnv` (masked variable-length pool of ready contract actions, deterministic transition `values += result`, prefix of action ids), `Scorer` (two-layer tanh, 8 hidden, numpy Adam, JSON checkpoint), `HeuristicPolicy` (H and common fallback), `run_episode` / `collect_round` (explicit loop), `run_arm` (S, D, R), `make_common` (round-0 demonstrations plus common behaviour-cloning checkpoint), `evaluate` (greedy, no teacher).
- `scripts/w4_rank.py`: `smoke`, `evaluate`; `collect` and `fit` as stand-alone modes are gated and refuse to run (the loops are used through `run_arm`).
- `tests/test_w4_rank.py`: 22 tests; together with `tests/test_w4_contract.py` 30 pass.

### Design as built
- **Pool**: every contract-legal write over the current values whose result is new, sorted by `action_id`. Distinct writes with the same result (for example 2+2 and 2*2) stay distinct actions. Optional deterministic `pool_filter`. Same pool and transition for all policies. Terminal when all goals are values; step cap `2*goals+4` (configurable).
- **Chosen vs executed**: each contract episode row stores `proposed_action` (the student's own choice, also recorded when the expert executes), `executed_action`, `expert_queried`, and `intervention = {source, expert_unavailable, mistake, label_status, recovery_of, recovery_successor_content_key}`. Mistakes are logged with the pre-decision state key and the successor key; the `on_mistake` hook receives (pre-state, executed action, successor). Every visited state is queried (tiny domain), so the successor is labelled when visited; a selective recovery query would use that hook.
- **Fallback**: empty pool or step cap returns the heuristic H rollout from the root and increments the fallback count (`outcome="fallback"`, reason, baseline length).
- **Mixture** = imitation `InteractiveTrajectoryCollector`: one `rng.uniform` per step, robot if `u > beta` (the expert's pick is the smallest `action_id` of the certified set; if there is none the student executes). Student roll-in samples from the softmax (as the earlier pilot); evaluation is greedy with ties to the smallest `action_id`.
- **Labels**: `SyntheticRelaxedLabels` (brute-force `w4_contract.relaxed_optimum`, scope `relaxed_full`). V is over the full legal set; Q(a) = 1 + V(successor). Certified set = pool actions with Q == V. No pool action attains V -> `coverage_miss` (never injected, excluded from the loss); V or Q unknown -> `withheld`. Emits contract `QueryRow`s (round-trip tested) as the interface for T's release.
- **Arms**: all start from one common checkpoint (seeded init, round-0 expert demonstrations at beta 1, normalisation statistics computed on train parents only and frozen, same NLL behaviour cloning). H = frozen heuristic. S rolls in with the frozen common checkpoint and trains on the aggregated data. D rolls in with its current model. R = D's roll-in, loss `min(5, Q(b)-Q(a)) * softplus(s(b)-s(a))` over certified unequal pairs, mean within state, then within parent, then across parents of the batch; ties give no preference; an unweighted control is `weight="unweighted"`. All arms: beta schedule (0.5, 0.0), data aggregated across rounds, identical steps, batch, learning rate, seeds. S and D use the same parent-level averaging for NLL. R keeps the common NLL checkpoint and swaps the loss in later fits (a freeze decision; R-minus-D therefore isolates the objective).

### Frozen feature schema `8f0518ec0f7ee292` (`16` per-action features, pre-execution only)
`op_plus, op_minus, op_times, op_div, bl_a, bl_b, bl_res, target_hit, res_divides_goal, goal_divides_res, goal_adjacent, goal_closeness, remaining_frac, free_slot_frac, step_frac, operand_share`.
No IDs, provenance, labels, future costs, hidden branches or program hashes; a test checks that features do not change when action ids change. Normalisation: mean/std over train-parent candidates of the common demonstrations.

### Tests (22, all pass; `PYTHONPATH=src pytest tests/test_w4_rank.py`)
- Env: fixture pool and labels ({1} -> {3,4}, limit 8: V=3, after 2 both 3 and 4 optimal); state hashes after a detour (same content key, different prefix hash and contract `state_key`, deterministic replay); action-order permutation (scores and greedy choice invariant); features exclude ids.
- Collection: beta endpoints (1: all executed = expert, no mistakes; 0: executed = student; 0.5 mixture); rows round-trip through `w4_contract.loads`; aggregation across rounds (rounds 0,1,2 retained, counts add up, common dataset untouched); S frozen roll-in vs D current (round-1 states identical, common checkpoint hash unchanged); absent best action (coverage miss counted, no injected target, excluded from NLL); all ties (all-tie fraction 1.0, no update); empty mask (fallback counted); step cap (fallback uses H); recovery hook count equals mistakes; normalisation ignores heldout parents; synthetic split respected.
- Losses: set-valued NLL value and finite-difference gradient; pairwise loss with cap 5, unweighted variant, unknown/tie skipping, finite-difference gradient; scorer backward gradient.
- Checkpoint: save/load identical file hash, identical scores, identical continuation after refit; same seed gives the same checkpoint.
- Library regression: two-action chain run through the real `imitation` `InteractiveTrajectoryCollector` (beta 1, 0.5, 0, 0.3; five seeds each) gives the same executed sequence as `mix_action`, the mixture used by the loop.

### Synthetic end-to-end smoke (fixture diagnostic only)
`scripts/w4_rank.py smoke` (seeds 0,1,2; 60 tiny parents, relaxed optimum 2..5, split by `synthetic_split`: 6 demo, 6+6 round parents from train, 17 heldout parents; 300 Adam steps per fit). Heldout greedy rollouts, no teacher. H: 17/17 solved, all optimal.

| arm/seed | solved | optimal | mean excess writes | teacher calls | states | all-tie frac | mistakes |
|---|---|---|---|---|---|---|---|
| seed0/S | 17/17 | 16 | 0.059 | 51 | 77 | 0.22 | 1 |
| seed0/D | 17/17 | 15 | 0.118 | 52 | 78 | 0.23 | 2 |
| seed0/R | 17/17 | 16 | 0.059 | 52 | 78 | 0.23 | 2 |
| seed1/S | 17/17 | 15 | 0.118 | 51 | 77 | 0.22 | 1 |
| seed1/D | 17/17 | 15 | 0.118 | 53 | 79 | 0.26 | 3 |
| seed1/R | 17/17 | 15 | 0.118 | 53 | 79 | 0.26 | 3 |
| seed2/S | 17/17 | 17 | 0.000 | 52 | 78 | 0.22 | 2 |
| seed2/D | 17/17 | 16 | 0.059 | 52 | 78 | 0.23 | 2 |
| seed2/R | 17/17 | 15 | 0.118 | 52 | 78 | 0.23 | 2 |

Reading: the toy domain is too easy to separate arms (H is already optimal; all learned arms are within one write of optimum on at most 2 parents; differences are 1-2 parents, three seeds on the same parents). No claim about S, D or R follows. Round-1 S and D are identical by construction (same roll-in). Mistakes are rare (0-2 per arm), so D's extra coverage over S is small here. About 22-25% of labelled states are all-tie for the pairwise loss.
The `corrected_trajectory` in `docs/plans/w4_rank-data/smoke_results.json` shows a student detour (step 1 marked `mistake`, recovery successor logged) that still solved after extra writes.

### Checkpoint hashes (sha256 of the JSON checkpoint, `docs/plans/w4_rank-data/`)
| checkpoint | sha256[:16] |
|---|---|
| seed0/common | `fa0702bf3c433d04` |
| seed0/S | `68adec4cf9a14b36` |
| seed0/D | `7aff98fefc4c51be` |
| seed0/R | `bdc27c941d77870b` |
| seed1/common | `068fb468c877c9f3` |
| seed1/S | `6a3eee775041ad14` |
| seed1/D | `56d7f67e67e49cc2` |
| seed1/R | `10a72ec129ac6566` |
| seed2/common | `0b4dc8244b5bb53a` |
| seed2/S | `16b5b948395f49f5` |
| seed2/D | `f2961e6ceeec2cb9` |
| seed2/R | `776036b37378498c` |

### CPU ledger (Phase 1, process CPU; cap 600, total L cap 1800)
| item | CPU-s |
|---|---|
| smoke tests (about 8 runs while developing, 3.4-5 each) | about 35 |
| smoke pipeline (2 runs, 2.3 each; includes label brute force) | about 5 |
| final tests rerun, import and collection | 5.3 |
| warm-up, compilation | 0 (no JIT; numpy only) |
| **Phase 1 total (estimate)** | **about 45** |
Phase 2 therefore starts with about 1,750 CPU-s of the 1,800 cap. Teacher calls in the smoke are brute force on tiny relaxed instances (about 51 per arm) and say nothing about T's teacher cost.

### Ready and blocked
- **Ready**: environment, scorer, H/S/D/R loop, losses with gradient checks, checkpoint reload, CLI, QueryRow emission.
- **Blocked until the gate**: any run on practice data (L release gate: a verified T or J intervention shorter than control before LNS and not worse after matched LNS). Not run here: beam guidance, the unweighted-pairwise control (supported by `weight`), validation, c14.
- **Open for the coordinator**: (1) T's label release (path, SHA) to run S/D/R on T's tiny fixtures; the join key needs agreeing, because contract `state_key` includes `episode` and `prefix_hash`, so I currently key labels by a path-independent content hash of (values, goals, limit). (2) Contract has no field for per-action Q on a state beyond QueryRows keyed by `state_key`; the loader for T's rows will need either T's states built through `ArithEnv.to_contract_state` or a content key. (3) The pool is the relaxed value-set model; physical-window pools from J need the same feature schema re-derived (register pressure from real free slots).
- Bottleneck status for L: not yet measurable (coverage, exactness, physical integration and savings are all unmeasured; no savings claim; remaining to 136,746 is unchanged at 15,195).

## Phase 2: join fix, S/D/R on T's exact labels, practice probe (S/D/R on practice: gated, unrun)

Gate evidence carried from the coordinator: practice_0120 J0 144 -> 143 before LNS; matched 10 s LNS 132/133/131 vs control 134/134/132. **Caveats: the gate is weak (LNS seed noise about +-5), and the winning windows came from exploratory tilings, not J's frozen list.**

**Outcome-blind note.** The probe protocol (window order sha256(state_key), candidate rule, Q formula, 0.5 s per-decide cap, 250 CPU-s cap, discarded warm-up) was committed before the probe ran. Known at freeze: J's results doc (8 T-feasible windows of ~1,182 eligible; gate parents 0012/0048/0091/0120).

### Join fix (blocking issue closed)
`State.content_key` now uses T's exact formula: sha256 of canonical (sorted values, sorted REMAINING goals, limit, scope)[:16] (`w4_rank.teacher_content_key`, scope `relaxed_full`). T's branch was merged read-only (`wave4/teacher` @ 24f6abc, T's files untouched). T's `SHA256SUMS` sha256 verified = `2be2b0e9042336e4004727b59a05a7e948a979b1c732d9073c099b136c76b47d`, and every file hash verified before use.
Tests (`TestTeacherJoin`): all 2,123 released relaxed states recompute to T's `content_key` (both my function and `w4_teacher.content_key`), 100%; every state the environment can visit from the 84 parents is in T's index (100% join); labels (status, V, Q, optimal set) equal my brute force on 20 parents; an empty join raises `JoinError` (`assert_joined`); a wrong sums hash is rejected. 35 tests pass (w4_rank 27 + contract 8).

### S/D/R on T's exact tiny labels (`scripts/w4_rank.py teacher-fixture`; fixture diagnostic, relaxed_full scope, proof_status EXACT only)
84 T parents (63 train, 21 heldout by `synthetic_split`, checked equal to T's split), 8 demo + 12 + 12 round parents, 300 Adam steps per fit, seeds 0-2, 915 teacher queries, 915 joined, 0 missed. Heldout greedy, no teacher: H, common checkpoint, S, D, R (regret-weighted) and R unweighted all solve 21/21 optimally on every seed (63/63 per arm). Student mistakes during collection: 0 in every arm and round. **Null by saturation**: the tiny domain has no headroom, S, D and R cannot be separated, and no claim about aggregation or ranking follows. All-tie fraction of labelled states is 0.37. Checkpoint hashes in `docs/plans/w4_rank-data/teacher_fixture_results.json`.

### Practice probe (exact first-write labels on J's train windows)
`scripts/w4_rank_probe.py`: J's release (states sha `1c7889ab...`, candidates sha `f44e9318...` verified), train windows in frozen sha order, J's offered first writes minus writes offered only by the T plan (never inject the oracle's own candidate), Q(a) = 1 + |D'| + optimal helpers via `helper_pulse.decide` (scope fixed_window, relaxed unlimited registers, 0.5 s per query, lane core 2 under flock, warm-up on the cheapest window discarded). Rows: `docs/plans/w4_rank-data/practice_probe_rows.jsonl` (sha `50bcbe68e990cdd1`).
- Cost: 252 CPU-s labelled **226 of 646 windows** (24 parents; 213 scan, 7 suffix, 6 region; mean 18.4 offered writes), about 1.1 CPU-s per window, 4,166 candidate queries; the remaining 420 windows are `not_run_cpu_cap`. A full depth-1 pass would cost about 720 CPU-s.
- Proof status of the 4,166 queries: 803 EXACT, 3,079 BOUNDED (certified Q > the incumbent window cost, lower bound only), 284 UNKNOWN (0.5 s cap). 49 windows contain an UNKNOWN; 33 have a non-exact baseline write.
- Signal: 193 of 226 windows have a certified unequal pair (some offered write is certified worse than another), 33 have none. Optimal-set size (windows with an exact best): 1 in 13, 2 in 34, 3 in 70, 4+ in 76: many equivalent best writes, so set-valued NLL (not a single label) is the right loss.
- **Strict-gain signal: exactly 1 of 226 windows has an offered write certified strictly better than the incumbent's own write** (consistent with J's 8 of ~1,182). The contrary rows are kept in the file.

### Why S/D/R on practice is gated, unrun
Exact labels exist at window entry within budget. What does not exist:
1. **Coverage (blocker)**: labels are single-decision. A DAgger or ranking arm needs the student's visited states, i.e. a candidate pool and exact labels at successor states of every student write (up to 6 per window). J's pool is generated from window definitions, not from an arbitrary successor value set, and T's label for practice is the window-level decide, not a per-write ranker. No deployable stepwise pool generator exists, and I did not write a new one (it would be a new J).
2. **Insufficient savings signal**: strict-gain states are about 0.4% of windows. D minus S (aggregation) and R minus D (ranking) cannot be measured with that many positive states, and training on the 8 known winning windows would be selecting on the outcome.
3. Budget arithmetic: the full 6-step labeling of the 646 windows is about 6 x 720 = 4,300 CPU-s, over the cap; the matched 10 s LNS rows (3 seeds x arms x parents) are unaffordable on top.
Therefore the S, D and R rows on practice_train are **gated, unrun; blocker = coverage** (no stepwise pool and labels on student-visited states), with insufficient savings as the second reason. No physical evaluation, no practice_val_once use, no c14 use, no LNS run by L.

### Phase 2 CPU ledger (cap 1,800 total)
| item | CPU-s |
|---|---|
| Phase 1 (estimate) | about 45 |
| tests, merge check, join development | about 30 |
| teacher-fixture S/D/R (3 seeds x 5 arms) | 2.6 |
| practice probe (incl. discarded warm-up 0.3) | 252 |
| **Total used** | **about 330** (about 1,470 unspent) |
Verification reserve untouched. The unspent budget was not used because no experiment in L's frozen plan is runnable without the missing stepwise pool.

### Status, overlap, recommendation
- Verified gain over v19b from L: none. Savings still required to reach 136,746: 15,195 (unchanged). L adds no savings of its own; its only possible contribution is ranking window repairs that J/T already enumerate exactly.
- Overlap: L's labels are T's oracle on J's windows, so any L gain would double-count J's. No combined portfolio number.
- Recommendation: **stop L on practice** unless the coordinator wants a stepwise pool generator (new work, J-owned) and a much richer positive-window supply; the fixture result is saturated and the practice signal is 1 strict-gain window in 226.
