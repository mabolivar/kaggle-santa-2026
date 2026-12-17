# Pilot3 D3: reprice the DAgger teacher without retraining (issue #5)

Branch `pilot3/d3-labels` (from `pilot3/manifest` @ d1e1732), stem `pilot3_labels`. manifest_hash = **`39b05cb02807b42c`**. No fitting, no new model, no new puzzle IDs, no reserved or incidence IDs, no defaults changed, nothing posted on GitHub.
Frozen protocol: `docs/plans/pilot3_labels-data/protocol.md`, committed (code, tests, protocol) before any repriced outcome (commit d6ed056). **Known at freeze:** all old (squeeze) labels and values, and D2's R8 rescoring of 33 frozen *student* vectors on validation (0121 [1,0,0,0] 275 -> 256; 0113 anchor 299 -> 297). **Unknown at freeze:** any R8 value of a training label state. The report script and the nearest-observation check were written after seeing results (post hoc, labelled).

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src ; PY=/home/user/wt3/venv-santa_dagger_pilot/bin/python
$PY -m pytest tests/test_pilot3_labels.py                                    # 6 tests
flock -n /home/user/wt3/bench2.lock taskset -c 2 $PY scripts/pilot3_labels.py run --tag a --max-cpu 600 --puzzles practice_0188 practice_0058 practice_0023 practice_0075 practice_0060 practice_0180
flock -n /home/user/wt3/bench3.lock taskset -c 3 $PY scripts/pilot3_labels.py run --tag b --max-cpu 600 --puzzles practice_0052 practice_0135 practice_0127 practice_0012 practice_0028 practice_0048
flock -n ... $PY scripts/pilot3_labels.py cases --tag a --puzzles practice_0121 ; ... cases --tag b --puzzles practice_0113
$PY scripts/pilot3_labels_report.py                                          # -> pilot3_labels-data/report.json
```
Code: `src/santa/pilot3_labels.py` (allocators, reconstruction, `Repricer`, `decide`), `scripts/pilot3_labels.py`, `scripts/pilot3_labels_report.py`, `tests/test_pilot3_labels.py`. Data (124 KB): `pilot3_labels-data/` `rows_a|b.jsonl` (training states, sha256 174afee5.., 809db7c0..), `cases_a|b.jsonl` (e77504e6.., 2176c045..), `report.json` (78ea6322..), `cpu_ledger.jsonl`, `protocol.md`. Versions: solver base 4f6f26a (pilot2/integration), Python 3.13, R8 = `schedule_squeeze` restarts 40, seed 0.

## Method (as frozen)
59 unique labelled states (12 puzzles) = every step of the demo, round 1 and round 2 files of seeds 0 and 1; 160 label rows (seed-1 demo labels are copies of seed 0, and round 1 is identical in Static and DAgger, so most states carry 2 to 4 label rows). Each state was rebuilt with `Sim` from root along its recorded action prefix and accepted only if the recorded state hash and 15-float observation both matched. Both alternatives (action 0 anchor, action 1 runner-up) were forced, completed with the frozen builder (all later decisions = anchor), and each completed pool was priced by `squeeze` (old expert, `program_of`) and by R8 `schedule_squeeze`, both verified by `check_program`; smaller wins, ties go to the anchor; missing witness loses to a verified one. Allocator id is in every cache key. Nothing was recorded-only: **every value was replayed** (the recorded values were used only as the comparison).

## 1. Replay of the old expert (gate)
Unreconstructible rows: **0 of 59**. Replayed squeeze values and labels equal the recorded ones on **59 of 59** unique states (so all 160 label rows). R8 values come from the same completed pools.

## 2. Training-label changes (unique states; label rows incl. repeats in brackets)
| | unique states [label rows] |
|---|---|
| states / puzzles | 59 [160] / 12 |
| non-anchor labels, old -> R8 | 12 -> 13 [38 -> 42] |
| **strict preference reversals** | **1 [4]** (0 -> 1; no 1 -> 0) |
| states where either alternative's physical cost changed | 3 [10] |
| ties (equal physical length, label = anchor), old -> R8 | 27 -> 28 [75 -> 77] |
| mean abs margin v0-v1, old -> R8 | 2.51 -> 1.07 |
| regret of the old label under R8 (R8 cost of old label minus R8 min) | 1 total [4 with repeats] |
| distinct puzzles with a reversal | **1 of 12** (practice_0012) |

By decision round (unique states [label rows]):
| rounds | states | reversals | cost changed | non-anchor old -> R8 | puzzles with a reversal |
|---|---|---|---|---|---|
| 6 and 12 | 25 [80] | 0 [0] | 0 [0] | 9 -> 9 [28 -> 28] | 0 |
| 18 and 24 | 34 [80] | 1 [4] | 3 [10] | 3 -> 4 [10 -> 14] | 1 |
(per decision: 6: 12 states, 0 changes; 12: 13, 0; 18: 17, 1 reversal; 24: 17, 0.)

The three states whose costs changed (all in rounds 18/24; old squeeze -> R8, [anchor, alternative]):
| state | old | R8 | virtual | old label -> R8 label | label rows |
|---|---|---|---|---|---|
| 0012 after [0,0], round 18 | 234, 244 | 234, **233** | 234, 233 | 0 -> **1** (reversal, margin 10 -> -1) | 4 |
| 0012 after [0,0,0], round 24 | 234, 294 | 234, 236 | 234, 236 | 0 -> 0 (alternative was 60 worse, now 2 worse) | 4 |
| 0058 after [0,1], round 18 | 241, 259 | 241, 241 | 241, 241 | 0 -> 0 (alternative 18 worse, now a tie) | 2 |
All other 56 states have identical squeeze and R8 lengths for both alternatives (R8 intervened only where the allocator was the binding constraint, matching D2's finding that it touched 2 of 33 vectors). For the 12 states with a non-anchor label, the margins are unchanged under R8. The one reversal is a 1-instruction gain (233 vs 234) that exists only in virtual length (the alternative has virtual 233, the old allocator lost 11 on it), and it sits on 4 repeated label rows (seeds x arms) of one state.

Unique states, distinct puzzles and repeated labels are kept apart above; the 4 reversal rows are one unique state.

## 3. Observability (post hoc)
The reversed state's observation has L-inf distance 0.031 to two practice_0060 states whose labels are the anchor under both allocators (distinct puzzles; within the 0.05 tolerance used in D2's audit). So the one correction is not separable from non-reversed states by the current 15 observation floats. With 1 reversal in 1 puzzle there is nothing to generalise.

## 4. Case studies (validation puzzles, previously exposed, separate, never fitted to; not training labels)
Labels at the root and early states of the anchor path (and 0121's student-deviation state), old -> R8 ([anchor, alternative], physical):
| state | old | R8 | label old -> R8 |
|---|---|---|---|
| 0121 root (6) | 259, 275 | 259, **256** | 0 -> **1** |
| 0121 after [1] (12) | 275, 257 | 256, 257 | 1 -> **0** |
| 0121 after [0] (12) | 259, 260 | same | 0 -> 0 |
| 0121 after [0,0] (18) | 259, 258 | same | 1 -> 1 |
| 0121 after [0,0,0] (24) | 259, 256 | same | 1 -> 1 |
| 0113 root (6) | 299, 280 | 297, 280 | 1 -> 1 |
| 0113 after [0] (12) | 299, 277 | 297, 277 | 1 -> 1 |
| 0113 after [0,0] (18) | 299, 301 | 297, **281** | 0 -> **1** |
| 0113 after [0,0,0] (24) | 299, 298 | 297, 277 | 1 -> 1 |
3 of 9 case-study states reverse (0121 twice, 0113 once). This explains D2's 0121 observation: under squeeze the first-decision action 1 loses by 16, under R8 it wins by 3 (virtual 256 vs 259). 0113's anchor continuation stays at 297 under R8 (Belady fallback, D2's "no fit found") while the 277 path is allocator-robust; at its round 18 the alternative's old 301 becomes 281. These puzzles were already exposed (D2); the counts are case-study evidence only, are not pooled with the training statistics, and the labels at validation states are not usable as training data.

## 5. Separation from D2
This study repriced the **teacher's training labels** at the training states (same states, same builder, allocator only). D2 rescored **frozen student outputs** (action vectors) on validation. The two answer different questions and neither number is reused in the other's table.

## 6. CPU ledger (hard cap 900)
Actual (process time, all ledgered in `cpu_ledger.jsonl`): training states **~443 CPU-s** (12 puzzles, per puzzle 16 to 52; node trees shared across states of a puzzle, so below the recorded 560 standalone), case studies **~85 CPU-s**, warm-up on practice_0038 and imports about 0.1 + interpreter starts, tests and report development **20 (estimated)**. **Total ~557 CPU-s** (cap not binding, all 59 states covered; no priority truncation). Runs under `flock -n` on lanes 2 and 3, chunks well under 15 min. The 0113 case study waited for a free lane.

## 7. Recommendation (plan's rule)
Actionable corrections must **recur across puzzles and be observable before the decision**. Training corrections: 1 reversal in 1 of 12 puzzles (>= 3 required) in rounds 18/24 only, zero in rounds 6/12 where nearly all non-anchor labels live (9 of 12), and the one reversed state cannot be distinguished from non-reversed ones by the current observation. **Defer: no separate replication or retraining under R8 is recommended on this evidence.** Report: R8 mostly changes the *costs of already non-preferred alternatives* (tie or margin shrink: mean |margin| 2.5 -> 1.1), not which action is best. The validation case studies show the allocator can matter on specific puzzles (0121, 0113), which is a reason to keep R8 as the evaluation allocator, not evidence for relabelling. A future matched Static/DAgger comparison, if the owner wants it, should resample training puzzles (not only seeds), use at least 3 seeds and use one allocator for labels and evaluation; this is a proposal only.

## Limitations
Training states come from 12 puzzles and 59 states, 12 non-anchor labels; the expert is still a one-step lookahead with an anchor continuation (continuation not re-optimised under R8). R8 results are the allocator's verdict with 40 restarts, not a lower bound. "Distinct puzzles affected" has little power at n = 12. Case-study states were chosen by the frozen list (anchor path plus 0121's deviation state), not exhaustively.
