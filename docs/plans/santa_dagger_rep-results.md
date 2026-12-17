# D2: DAgger replication (seed 1), frozen-policy allocator swap and audit (issue #5)

Branch `pilot2/d2-dagger-rep`, stem `santa_dagger_rep`. manifest_hash (pilot2) = **`07e4e410adfb6e1c`** (train/val splits equal to the pilot-D manifest, checked). No dev30, no reserved IDs, no retraining with a new teacher, no model escalation, no GitHub posts, no defaults changed.
Seed-0 numbers are the committed pilot-D data (`docs/plans/santa_dagger_pilot-data/`, untouched). Seed 0 and seed 1 are two seeds on the **same 12 validation puzzles**, shown side by side and never pooled as independent puzzles.

**Outcome-blind note.** The parameterisation, rescoring runner (commit da90ac8) and audit runner (110f40c) were committed before any seed-1 outcome was read. Known at freeze: all seed-0 outcomes (pilot D results, including that 0113 carries 22 of DAgger's 25 instructions). The report script and the extra probability look-ups at 0113/0149/0121/0013 were written after seeing results and are labelled post hoc.

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src ; PY=/home/user/wt3/venv-santa_dagger_pilot/bin/python
$PY -m pytest tests/test_santa_dagger_rep.py                          # parameterisation proof (3 tests)
# seed 1 (original settings), each stage under flock on a bench lane:
$PY scripts/santa_dagger_pilot.py demo  --seed 1 --out DIR ; ... round --round 1 --n 4 ... ; round --round 2 --n 4 ... ; eval --direct 0 ... ; analyze ...
$PY scripts/santa_dagger_rep_rescore.py --out DIR --eval seed0=<seed0 eval_rows> seed1=<seed1 eval_rows>
$PY scripts/santa_dagger_rep_report.py RESCORE_DIR report.json ; $PY scripts/santa_dagger_rep_audit.py --seed seed0=... seed1=... --rescore RESCORE_DIR --out audit.json
```
Data (500 KB) in `docs/plans/santa_dagger_rep-data/`: `seed1/` (checkpoints, round JSON, eval rows, analysis, ledger; scratch dirs omitted), `rescore/` (all vectors, both allocators, per-step obs and state hashes), `report.json`, `audit.json`.

## 1. Parameterisation (seed 0 unchanged)
`scripts/santa_dagger_pilot.py` gains `configure(seed, out)` and `--seed/--out`. Default (seed 0, out = the original pilot-data dir) is the original code path; all seed-derived values are `1000*SEED+...` as before. Proof (`tests/test_santa_dagger_rep.py`): defaults equal original constants/paths; running the seed-0 `demo` stage with a different out dir from the committed round-0 data reproduces the committed `common_bc.pt` **bit-for-bit** (every tensor `torch.equal`); seed 1 gives a different initialisation. No committed seed-0 file changed (`git status` clean for them).
Deviation, stated plainly: the seed-1 round-0 demo (beta = 1, expert always executed) is seed-independent by construction (deterministic expert, deterministic simulator), so I copied seed 0's round-0 labels and demo dataset instead of recomputing them (saves about 154 CPU-s). Seed 1 therefore differs from seed 0 in BC initialisation, minibatch order, beta draws and student sampling in rounds 1-2, not in the demo labels or puzzles.

## 2. Seed-1 replication, original settings
Same CTRL (6, 12, 18, 24), expert, 16 labels/round/arm, NB = 3000, beta 1/0.5/0, train and validation puzzles from the manifest, K = 128, evaluation by argmax student alone.

Collection (training puzzles, seed 0 | seed 1):
| round | arm | expert != anchor | student(argmax) != expert (regret) | episodes off the anchor path | states (shared with other arm) |
|---|---|---|---|---|---|
| 1 (beta .5) | Static = DAgger | 4 \| 3 | 5 (10) \| 4 (6) | 2 \| 2 | identical in both arms |
| 2 (beta 0) | Static | 5 \| 5 | 5 (11) \| 5 (11) | 0 \| 0 | 16 (10 \| 14) |
| 2 (beta 0) | DAgger | 3 \| 5 | 3 (3) \| 5 (11) | 3 \| 2 | 16 (10 \| 14) |

In seed 1 DAgger's round-2 data barely differ from Static's (14 of 16 states shared, same expert-label count, same student regret 11), so the corrective effect seen in seed 0 (regret 11 -> 3) did not appear.

Validation, verified physical length with the original allocator (`squeeze`), totals over 12 puzzles:
| arm | seed 0 | seed 1 |
|---|---|---|
| anchor | 2179 | 2179 |
| BC | 2196 (+17) | 2196 (+17) |
| Static | 2195 (+16) | 2198 (+19) |
| DAgger | 2170 (-9) | 2198 (+19) |

Paired (savings = comparator minus arm, positive = first arm shorter; W/T/L over 12 puzzles; bootstrap resamples puzzles, 5000, 95%). "no 0113" drops practice_0113 (11 puzzles). Physical = `squeeze`. Virtual = number of definitions in the frozen pool (allocator independent).
| comparison | metric | seed | W/T/L, savings | bootstrap | no 0113: W/T/L, savings |
|---|---|---|---|---|---|
| DAgger vs Static | physical | 0 | 3/8/1, +25 | [-3, 72] | 2/8/1, +3 [-5, 13] |
| DAgger vs Static | physical | 1 | 0/12/0, 0 | [0, 0] | 0/11/0, 0 |
| DAgger vs Static | virtual | 0 | 2/9/1, +3 | [-5, 13] | 2/8/1, +3 |
| DAgger vs Static | virtual | 1 | 0/12/0, 0 | [0, 0] | 0/11/0, 0 |
| DAgger vs anchor | physical | 0 | 3/7/2, +9 | [-44, 67] | 2/7/2, -13 [-48, 10] |
| DAgger vs anchor | physical | 1 | 1/8/3, -19 | [-53, 1] | 1/7/3, -19 [-52, 1] |
| DAgger vs anchor | virtual | 0 | 3/8/1, +6 | [-3, 17] | 3/7/1, +6 [-3, 17] |
| DAgger vs anchor | virtual | 1 | 2/8/2, 0 | [-8, 9] | 2/7/2, 0 [-8, 9] |

Seed 1 DAgger and Static took identical action vectors on all 12 puzzles. The seed-0 DAgger advantage did not replicate: seed 1 DAgger = Static exactly, and both are +19 vs anchor. Without 0113 the seed-0 edge is +3 over Static (2/8/1: 0149 +4, 0013 +1 vs 0193 -2) and negative vs anchor on physical length. Seed-0 wins come from two puzzles only (0113 +22, 0149 +4), both through the same single deviation (action 1 at decision 2).

## 3. Frozen-policy allocator swap (no retraining)
For the 33 distinct (puzzle, action-vector) pairs executed by any arm in either seed (plus the seed-0 direct expert on 4 puzzles), the deterministic build was replayed, the identical frozen pool allocated with `squeeze` and with R8 `schedule_squeeze` (restarts 40, seed 0), and each program checked with `check_program`. All 33 verified under both allocators; zero allocator errors; `squeeze` lengths equal the stored pilot evaluation lengths on all vectors. Complete for all 12 puzzles (no cap stop).

Totals over 12 validation puzzles (physical length; virtual length shown for reference):
| arm | seed 0 squeeze | seed 0 schedule_squeeze | seed 1 squeeze | seed 1 schedule_squeeze | virtual (s0 \| s1) |
|---|---|---|---|---|---|
| anchor | 2179 | 2177 | 2179 | 2177 | 2157 \| 2157 |
| BC | 2196 | 2175 | 2196 | 2175 | 2155 \| 2155 |
| Static | 2195 | 2174 | 2198 | 2177 | 2154 \| 2157 |
| DAgger | 2170 | 2151 | 2198 | 2177 | 2151 \| 2157 |
| direct expert (first 4 puzzles, seed-0 run only) | 907 | 907 | n/a | n/a | 907 |

Paired under `schedule_squeeze` (same layout):
| comparison | seed | W/T/L, savings | bootstrap | no 0113 |
|---|---|---|---|---|
| DAgger vs Static | 0 | 3/8/1, +23 | [-3, 66] | 2/8/1, +3 [-5, 13] |
| DAgger vs Static | 1 | 0/12/0, 0 | [0, 0] | 0/11/0, 0 |
| DAgger vs anchor | 0 | 4/7/1, +26 | [-1, 69] | 3/7/1, +6 [-3, 17] |
| DAgger vs anchor | 1 | 2/8/2, 0 | [-8, 9] | 2/7/2, 0 [-8, 9] |

What changed: `schedule_squeeze` altered only 2 of 33 vectors.
* practice_0121, vector [1,0,0,0] (BC, Static and DAgger in both seeds): 275 -> **256** (pressure-exact, 0 rebuilds, equals virtual 256). Most of the "students are worse than anchor" signal in both seeds is this one allocator loss: under `squeeze` +16, under R8 the student is 3 shorter than the anchor (259). Without it, the remaining physical differences vs anchor are small.
* practice_0113, anchor vector [0,0,0,0]: 299 -> 297 (Belady fallback on the best pressure order, peak 49, 20 rebuilds). The 20 rebuilds remain: **no fit found** by R8 for this DAG within its 45 orders; no impossibility is claimed (no lower-bound certificate was computed). DAgger's own vector (277, no rebuilds) stays 20 shorter than the anchor, so the 0113 gain is real under both allocators and is a virtual-length gain, not an allocator artefact.
* All other 31 vectors: `schedule_squeeze` returned `squeeze`'s program (zero intervention).
Hence: the seed-0 DAgger-vs-anchor sign is allocator dependent (+9 -> +26, no 0113: -13 -> +6); DAgger-vs-Static is not (+25 -> +23, no 0113 +3 either way); seed 1 is a tie under both allocators.
Replay CPU (charged): 224.8 CPU-s (of which squeeze 0.1, schedule_squeeze 0.2; the rest is rebuilding the simulator nodes, standalone 211.1). Node cache shared across arms and seeds, so this is below the sum of per-vector standalone costs.

## 4. Audit (before any expansion; data in `audit.json`, offline from stored states)
* **Late-round expert deviations (rounds 18 and 24).** Over all labelled training states (59 unique states, both seeds), the expert departs from the anchor at 7/20 (round 6), 8/20 and 6/20 (round 12; seed 0 | seed 1), but at only 2/20 and 4/20 (round 18) and 2/20 and 2/20 (round 24). On unique states of rounds 18 and 24: 3 of 30 (seed 0) and 3 of 26 (seed 1), all of size 1, 1 and 3 instructions. Early deviations are larger (up to 6). So almost all learnable signal sits in two decision positions; the late decisions are close to "always the anchor" with tiny gains (12 non-anchor labels in total among 59 states).
* **Student action probabilities.** Collection policy p(action B): round 1 mean 0.07 (seed 0) / 0.08 (seed 1), max 0.99/1.0, one decision in (0.1, 0.9). Round 2 Static (frozen original student): essentially 0 everywhere (max 6e-4 / 3e-4), which is why it never leaves the anchor path. Round 2 DAgger (post-round-1 student): seed 0 p_B in (0.56 to 0.75) at decision 12 on all four puzzles, 5 uncertain decisions; seed 1 max 0.28, 4 uncertain decisions. On validation: Static and DAgger finals have 33 and 23 (seed 0), 21 and 21 (seed 1) of 48 decisions with p_B in (0.1, 0.9) and 4-7 within (0.4, 0.6); BC is nearly deterministic (2 uncertain). Post hoc probe: the two seed-0 DAgger wins are razor-thin argmax flips at decision 2: 0113 p_B 0.673 (Static 0.177, BC 0.265), 0149 p_B 0.522 (Static 0.42); in seed 1 the same states have 0.075 and 0.027 so the flip never happens. The seed-0 edge is explained by two probabilities crossing 0.5, not by a stable behavioural difference.
* **Observation collisions.** 59 unique labelled states: 2 groups share an identical observation (rounded to 6 dp), with **the same** label (no conflicting exact collision). Near collisions with different expert labels: 0 pairs at L-inf tol 1e-3, 1 of 3 pairs at 1e-2, 4 of 13 pairs at 5e-2. The 15-float observation therefore does separate most labelled states but nearly-identical-observation states with opposite labels exist; labels per state are consistent across seeds and arms. Validation decision observations sit a median 0.10 (max 0.17) L-inf from the nearest labelled training observation, i.e. the students extrapolate from 59 points; the 3000-update fits (training accuracy 100%) are interpolation of a tiny set.
* **Visited-state overlap.** Round 2 labelled states, Static vs DAgger: seed 0 shares 10 of 16 (Static 16 of 16 labels on the anchor path, DAgger 7 of 16), seed 1 shares 14 of 16 (16 vs 12 on the anchor path). Validation trajectories, Static vs DAgger: seed 0 share 40 of 48 states (DAgger 29 and Static 25 states off the anchor path), seed 1 share 48 of 48 (identical).
* **On-policy collection vs action-space definition: what these data can and cannot separate.** The action space (two legal actions at four fixed rounds, one-step-lookahead expert with the frozen builder as continuation) is held fixed across Static, DAgger, BC and seeds, so the comparison Static vs DAgger isolates the data-collection distribution from the action-space definition *within this one space*: the only difference is which states round 2 visits. On that question, the evidence is: seed 0 shows a different state distribution (3 of 4 DAgger episodes leave the anchor path) with lower corrective regret on collected states (11 -> 3) and a +25 vs Static at validation driven by two threshold crossings; seed 1 shows 14/16 shared states, equal regret (11 vs 11) and zero validation difference. So on-policy collection changes the visited states by 2 to 6 of 16, and its length effect is not reproduced. The data **cannot** say whether a different action space (more candidates, other decision rounds, pairwise or cost-to-go labels) would make on-policy collection matter, nor whether the allocator-induced loss at 0121 is part of the teacher's label noise (the expert labels are computed under `squeeze`; under R8 the anchor-vs-action-1 ordering at 0121 differs by 3, so some labels in the training set may be wrong under R8). That last question needs the re-labelled retraining the owner separated out as a later step; it was not run.

## 5. CPU ledger (budget 1,800)
| item | CPU-s |
|---|---|
| seed 1 stages (ledger `seed1/cpu_ledger.jsonl`): demo 7.8, round 1 140.7, round 2 143.1, eval 169.3, analyze 1.6 | 462.5 |
| allocator-swap replay (12 puzzles, 33 vectors) | 224.8 |
| tests, untimed numba warm-up, audit, report, probes (development, estimated from process times) | about 45 |
| **total** | **about 730** |
Timed stages ran under `flock` on bench lanes 2 and 3 (`taskset`), each stage under 15 minutes, numba warmed untimed first. Seed-0 evaluation of the direct expert was not repeated for seed 1.

## Conclusions
1. The seed-0 pilot signal does not replicate. With the original settings seed 1 gives DAgger = Static on every validation puzzle and both are +19 vs anchor. Seed 0 and 1 are not independent puzzle samples (same 12 puzzles), and the seed-0 advantage is two puzzles (0113, 0149) via one argmax flip each at probability about 0.5-0.67.
2. The allocator matters for the anchor comparison but not for DAgger vs Static: R8 removes the 0121 loss (-16 to +3 for all students in both seeds), turning "students lose to the anchor" into a tie in seed 1 and a modest win in seed 0 (+26, +6 without 0113).
3. 0113's DAgger gain is robust to the allocator (virtual 277 vs 299/297 anchor), but it is one puzzle.
4. The audit points at data scale, not the learner class: 59 labelled states, 12 non-anchor labels, most of them in the first two decision rounds, observations from validation far from any training state.

## Limitations
Two seeds, one set of 12 validation puzzles (seed differences measure student/collection randomness only, not puzzle sampling); the seed-1 demo labels are copied, not recomputed; the direct expert was run for seed 0 only; the expert's labels are under `squeeze` (re-labelling under R8 was deliberately not done); the 33 replayed vectors use R8 with its frozen 40 restarts, a "no fit found" is the allocator's verdict only; CPU for development is estimated.

## Next steps (not run)
* If the owner wants the DAgger question kept open: retrain with a teacher repriced under R8 (same allocator for every label, equal expert budget), as a separate step; do not enlarge the model or the label set until the late-round signal (12 non-anchor labels of 59) is shown to be learnable at all, e.g. by at least 24 puzzles per round and 3+ seeds with puzzles resampled, not just seeds.
* Check whether 0121's loss and the labels at its decision points change under R8 before reusing any current label.
