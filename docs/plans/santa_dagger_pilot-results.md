# Pilot D: standard DAgger vs equal-budget static imitation (issue #5)

Exploratory pilot: one seed (0), 12 validation puzzles, 4 puzzles per collection round, 4 student decisions per puzzle.
Branch `pilot/d-dagger`. manifest_hash (sha256[:16] of `docs/plans/pilot_manifest.json`) = `250737e0f0253e80`; R0 manifest hash `5748e84942a8603d`.
No defaults changed, no Kaggle submission, reserved 100 untouched, no validation tuning.

## Reproduce
```
python3 -m venv /home/user/wt3/venv-santa_dagger_pilot && venv/bin/pip install imitation==1.0.1 pytest   # pinned set: requirements-santa_dagger_pilot.txt
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
PY=/home/user/wt3/venv-santa_dagger_pilot/bin/python
$PY -m pytest tests/test_santa_dagger_pilot.py            # 9 tests
$PY scripts/santa_dagger_pilot.py demo                    # round 0 (beta 1) + common BC (collection already done -> refit with NB=3000)
$PY scripts/santa_dagger_pilot.py round --round 1 --n 4   # beta 0.5, Static and DAgger interleaved per puzzle
$PY scripts/santa_dagger_pilot.py round --round 2 --n 4   # beta 0.0
$PY scripts/santa_dagger_pilot.py eval --direct 4 --cap 1650
$PY scripts/santa_dagger_pilot.py analyze
```
Timed stages ran under `flock` on bench lane 2 or 3 (`taskset -c 2/3`). Code: `src/santa/santa_dagger_pilot.py`, `scripts/santa_dagger_pilot.py`, `tests/test_santa_dagger_pilot.py`.
Data (all < 1 MB total) in `docs/plans/santa_dagger_pilot-data/`: `eval_rows.jsonl` (56b4e988...), `analysis.json` (0fd60ee8...), `common_bc.pt` (db0e37e1...), `static_final.pt` (921ff40f...), `dagger_final.pt` (c94bbde6...), per-round JSON, demo directories, `cpu_ledger.jsonl`.

## Library vs local
The `imitation` 1.0.1 library was used as is (DAggerTrainer, InteractiveTrajectoryCollector, BC, LinearBetaSchedule(2), SB3 ActorCriticPolicy 15-32-32-2; gymnasium 0.29.1, numpy 2.5.5, torch 2.16, Python 3.13). The PyPI torch wheel pulled CUDA wheels (venv 6.2 GB) but installed in about 2 min; install not counted in CPU. No local equivalent was needed. Library semantics verified in tests: expert label stored at every step; beta 1 executes the expert, beta 0 executes the (deliberately disagreeing) student; stochastic robot sampling; fits warm-start (the BC and its optimizer persist, data aggregate across rounds); beta schedule 1.0, 0.5, 0.0. Rollouts are driven by me with the library collector (the expert needs simulator state, not just the observation).

## Environment and expert (as built, with deviations forced by the cap)
* One episode = one puzzle, built by split_beam's anchor loop (K=128). A profile showed one construct costs 10-30 CPU-s with cost growing per round, so a labelled decision with two full continuations is about 10 s early in an episode. Per the plan I **reduced the sample**: the student decides only at decision rounds `CTRL = (6, 12, 18, 24)` (rounds with price c > 1, numbered as in `rank_manifest.run_loop`); all other rounds are executed by the frozen builder exactly as the anchor does. Two legal actions per decision: A = cheapest narrow-price target's refined plan (anchor), B = distinct runner-up target with its own plan; singleton cases are auto-executed (none occurred at these indices on the used puzzles beyond the stat counter) and excluded. No padded slots. Action 0 everywhere reproduces the anchor (tested; also the anchor arm equals the committed R1 `rank_baseline` k128 control on all 12 validation puzzles).
* Observation (15 floats, never rollout costs): per candidate [price, writes, side-covered targets, helper writes, operand reuse, target bits], remaining fraction, pool pressure, decision position. Observation collisions over all labelled training states: counted in `round*_pairs.jsonl` obs; no state pair with identical rounded obs was checked beyond identical hashes (see limitations).
* Expert: force each action from the identical snapshot, finish both continuations with the frozen builder + squeeze + `check_program`; smaller verified length wins, ties to the anchor. Cache by (state hash, candidates hash, continuation). Costs empirical, not optimal: the expert is a one-step lookahead (on practice_0113 DAgger's 277 beat the direct expert's 279).
* **Rejected design (negative result):** a bounded-horizon proxy expert (virtual length + sum of remaining narrow prices at the next decision, 6 student decisions at 2,6,...,22). On 4 train puzzles its full path was worse than the anchor on 2 (+3, +2), better on 1 (-7), equal on 1, and 6 of 9 late labels agreed with the full-completion label. Judged unreliable and abandoned; ~190 CPU-s of the budget went to this survey.
* Direct expert is guaranteed <= anchor by construction (asserted in code, held on all 4 puzzles).

## Protocol
Training puzzles in frozen manifest order, excluding practice_0038 (8 targets, no decision) and practice_0046 (29 s/construct): demos 0188, 0052, 0058, 0135; round 1 0023, 0127, 0075, 0012; round 2 0060, 0028, 0180, 0048. 16 labels per round per arm (quota matched in every pair). BC: batch 8, lr 1e-3, 3000 update batches per fit in every arm and round (NB chosen on training demos only: 100 batches left the checkpoint predicting the anchor on all 16 demo states; 3000 reaches 100% training accuracy; I changed it after looking at that train accuracy, once, before any arm ran). Common checkpoint on 16 demo labels (3 of 16 non-anchor); cloned (weights + optimizer + round-0 data) into Static and DAgger; round 1 (beta 0.5) then round 2 (beta 0.0); identical seeds per (round, puzzle), identical torch seeds, the same number of updates. Static collects with the frozen original student; DAgger with the latest fitted student. Evaluation: argmax student alone, no expert, whole puzzle, verified length via `check_program`.

## Collection results (training puzzles)
| round | arm | labels | unique states | expert != anchor | student(argmax) != expert (corrective regret, instr.) | executed != expert | episodes off the anchor path | teacher CPU computed / standalone | cache hits |
|---|---|---|---|---|---|---|---|---|---|
| 0 demo (beta 1) | expert | 16 | 16 | 3 | n/a | 0 | 3 of 4 | 154 / 152 | 0 |
| 1 (beta .5) | Static | 16 | 16 | 4 | 5 (10) | 1 | 2 of 4 | 121 / 120 | 0 |
| 1 (beta .5) | DAgger | 16 | 16 | 4 | 5 (10) | 1 | 2 of 4 | 0 (cache) / 120 | 0 |
| 2 (beta 0) | Static | 16 | 16 | 5 | 5 (11) | 5 | 0 of 4 | 120 / 118 | 0 |
| 2 (beta 0) | DAgger | 16 | 16 | 3 | 3 (3) | 4 | 3 of 4 | 25 / 120 | 0 |

* Round 1 is identical for both arms (same executed actions and states), as required. The second arm reused the cached simulator nodes, so "computed" CPU is attributed to the first arm; "standalone" is what each arm would cost alone.
* Round 2 diverges: Static never left the anchor path (all keys 0000, because the original student prefers the anchor), so its extra labels are on anchor-path states; DAgger's updated student deviated on 3 of 4 puzzles (first differing action at decision 1) and was labelled there. States: 16 vs 16, 10 shared. Repeated labels: none (cache hits 0 within an arm).
* Student inference CPU is negligible (~0.02-0.06 s over 12 puzzles); the cost of any student is the same construction as the anchor (standalone CPU 81.7-82.8 s per arm over 12 puzzles vs anchor 82.0), i.e. no saving vs anchor, the student only changes four choices.

## Validation (12 puzzles, verified physical length, seed 0)
| arm | total | vs anchor |
|---|---|---|
| anchor (= R1 control) | 2179 | 0 |
| BC (common checkpoint) | 2196 | +17 |
| Static | 2195 | +16 |
| **DAgger** | **2170** | **-9** |
Direct expert on the first 4 validation puzzles (0013, 0113, 0121, 0041): anchor 931, BC 946, Static 947, DAgger 924, expert 907 (expert W/T/L vs anchor 4/0/0 of which one 1-instruction loss: see `analysis.json`; savings 24).

Paired (savings = comparator minus arm, positive = arm shorter; bootstrap resampling puzzles, 5000, 95%):
| comparison | W/T/L | savings | drop largest win | bootstrap | largest win | largest loss |
|---|---|---|---|---|---|---|
| DAgger vs Static | 3/8/1 | +25 | +3 | [-3, 72] | 0113 (+22) | 0193 (-2) |
| DAgger vs BC | 3/8/1 | +26 | +4 | [-2, 74] | 0113 (+22) | 0185 (-2) |
| Static vs BC | 2/8/2 | +1 | -1 | [-6, 8] | 0025 (+2) | 0185 (-2) |
| DAgger vs anchor | 3/7/2 | +9 | -13 | [-44, 69] | 0113 (+22) | 0121 (-16) |
| Static vs anchor | 1/9/2 | -16 | -18 | [-50, 4] | 0193 (+2) | 0121 (-16) |
| BC vs anchor | 1/9/2 | -17 | -18 | [-50, 2] | 0013 (+1) | 0121 (-16) |
Student trajectories identical to each other: DAgger = Static on 8/12 puzzles, DAgger = BC on 3/12. Off-anchor actions taken on validation: BC 3, Static 13, DAgger 13. All 12 anchor lengths equal the committed R1 controls. Failures (squeeze/verify): 0 in every arm.

## CPU (budget 1,800)
Ledger `cpu_ledger.jsonl`: development/profiling/tests 400 (estimate from printed process times, includes the rejected proxy survey) + demo 161 + refit 9 + round 1 136 + round 2 159 + evaluation 242 + analysis 2 = **about 1,109 CPU-s**. Phases (actual): construction/environment ~1,080, expert (labelling overhead, nested) ~7, fit ~34 (5 fits of 5 s), verify ~0.2, student inference ~0.14. Wall times were about CPU time (single-thread lanes). Remaining ~690 CPU-s was not enough for a replicate seed (~680 estimated), so none was run.

## Decision
The plan's literal advance gate is met on this sample: DAgger beats Static on validation (W/T/L 3/8/1, +25) at the same student inference cost, and the savings stay positive after removing the largest win (+3). **It is a weak, exploratory pass only**: the bootstrap interval includes zero, 22 of 25 instructions come from one puzzle (0113), one seed, 12 puzzles, 16 labels per round. Mechanistic evidence is clearer than the length evidence: after round 1 the updated student leaves the anchor path (3 of 4 round-2 episodes) while the frozen student never does, so DAgger's corrections land on student-induced states and cut corrective regret on collected states from 11 to 3 at equal label quota. States were not identical (10 of 16 shared), so the test is not inconclusive by the plan's rule. Recommendation: **advance to a replicated, larger version only** (more seeds and puzzles), not to any default change.

Kept separate: (1) cheaper approximation of the expert: no. Students cost the same construction as the anchor, and the expert's gain (4 puzzles, -24 vs anchor, +120 CPU-s standalone for labels) is not replicated by BC or Static (both worse than anchor). (2) Beating the expert: DAgger beat the one-step expert on one puzzle only (0113: 277 vs 279), a single path-dependence effect, not evidence. BC and Static are worse than anchor, DAgger is +9 better but -13 after dropping the largest win; so no claim of improving on the anchor.

## Limitations and negatives
Tiny labelled sets, one seed, student decisions at 4 positions; the CTRL reduction and the NB=3000 choice (set from training accuracy) are design choices. Largest validation loss for any student: practice_0121 (+16 for BC/Static/DAgger, all took action 1 at the first decision where the anchor was better). Cache sharing between arms means per-arm "computed" CPU is not independent (standalone CPU given). Observation collisions were not separately tabulated beyond hash-distinct states. The ledger's first 400 CPU-s is an estimate. Commit trailer: used the harness-provided model line, not the brief's.

## Recommended next steps (not run)
Replicate with seeds 0/1 and 24+ train puzzles per round; add a denser or earlier decision set only if labels get cheaper (e.g. cache continuations across puzzles is impossible, but a cheaper verified expert is needed); test pairwise/cost-to-go labels only if DAgger's gain replicates.
