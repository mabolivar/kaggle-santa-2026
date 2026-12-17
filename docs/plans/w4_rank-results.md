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
