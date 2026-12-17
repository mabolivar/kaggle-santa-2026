# C: conditional width retry followed by identical LNS (stem `rank_pipeline`)

Manifest hash `a7aa78d8eb7b4b19`. Base solver `2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e`. Branch `pilot/c-pipeline`.
**Status: protocol frozen before any timed run (this section); results are appended below.**

## Frozen protocol (committed before timing)
- Arms: anchor = `construct_alt` nalt=1 (== `split_beam.construct`), U7 = `construct_alt` nalt=8 exact window=3,
  both pool 128 via `rank_baseline.run_control`. Pool 96 is built for an arm only if its 128 allocation is not an
  exact fit (or fails); the shorter valid program is kept, ties keep 128. Independent per arm. Charge every build.
- LNS: `value_lns.improve`, 10 s, seeds 0 and 1, identical on both arms, started from the exact selected program
  (entering sha logged and asserted equal to the selected sha). Construction is deterministic, so it is run once
  per (ID, arm) and its CPU is charged to each seed's row. Seed order alternates across seeds.
- Equal-total-cost comparison (rule frozen here): per ID, the arm with the lower construction CPU (all builds) gets
  extra LNS time equal to the other arm's construction CPU minus its own, capped at 30 s (so LNS = 10 s + diff).
  The costlier arm keeps its 10 s result. Identical-LNS and equal-total-cost results are reported separately.
- `both` (always build 96) is a separate control and is NOT run in this pilot (budget); R1 holds it for practice.
- Subset (amendment before any timed run, made after review: the first draft picked both-exact IDs that U7 had
  already won, which is outcome-selected). The cap makes 37 pairs infeasible (construction alone about 1,000 CPU s
  for both arms with retries, plus at least 40 s of LNS per ID). Frozen rule:
  - allocation-stressed stratum (either arm non-exact in U7 rows): `0751` (anchor exact, U7 non-exact), `0357`,
    `0494` (anchor non-exact, U7 exact), and the cheapest both-non-exact `0968`, `0447`, `0759`;
    `0856`, `0239` (and `0446`, `0992`) are not run for construction cost;
  - both-exact stratum (28 IDs): outcome-blind, seeded shuffle `random.Random(0)` of the both-exact IDs with
    construction CPU <= 20 s and length > 10 (25 IDs), first 8 taken: `0938, 0021, 0864, 0996, 0275, 0492, 0516, 0947`.
    Their prior U7-vs-anchor physical W/T/L is 4/4/0 (stratum of 28: 13/14/1), so the sample is mildly favourable.
  - Order, strata interleaved: `0751, 0938, 0357, 0021, 0968, 0864, 0494, 0996, 0447, 0275, 0759, 0492, 0516, 0947`.
    One ID at a time (complete pairs only); stop when the whole-process CPU ledger reaches 1,600 s.
  - The subset deliberately over-represents stressed IDs (6 of 14 vs 9 of 37 in dev30): report per stratum, never as
    a dev30 estimate.
- Matched result: the matched-cost arm result is the single longer run (a fresh wall-limited run), never the best of
  it and the 10 s run.
- Ledger: whole-process `time.process_time()` per ID run (imports, numba load, warmup, builds, LNS) plus the unit
  tests and smoke run on the dev cores.
- Lanes: LNS is wall-limited, so every ID runs under `flock -n` on bench lane 2 or 3. Dev and tests on cores 0-1.
- Verified: every stored program is replayed with `verify.check_program`. Reserved IDs are never loaded.

## Frozen secondary screen (written after the main run finished, before any M12 timing)
Subcommand `m12`. IDs: the next outcome-blind both-exact IDs from the same seeded shuffle with construction CPU
<= 10 s that are not in the main subset: `scored_0618, 0930, 0578, 0136, 0134, 0461` (no result on them seen).
Arm LA: `split_beam_la.construct_la(K=128)` + squeeze + `check_program`, then 10 s `value_lns` seed 0. Incumbent
arm: verified `v18` program (path and sha256 in the manifest, read-only), `value_lns` seeds 0 and 1, each for
(LA construction CPU + 10 s) wall seconds, i.e. equal total CPU. No pool-96 retry on either side. Failures counted.
LA beats the incumbent only if its length is strictly shorter than both incumbent seeds. Budget for this screen: at
most about 400 CPU s; the ledger below includes it.

---
# Results (appended after the runs)

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
taskset -c 0-1 python3 -m pytest tests/test_rank_pipeline.py          # 9 tests
# main pairs, one ID at a time under a bench lane (IDs in the frozen order above):
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/rank_pipeline.py run --id scored_0751   # then 3 lane fallback
python3 scripts/rank_pipeline.py report ; python3 scripts/rank_pipeline.py ledger
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/rank_pipeline.py m12 --id scored_0618
```
Commits on `pilot/c-pipeline`: 869e8fb (code, tests, first protocol), then the subset amendment, the M12 freeze and
this report (see the branch head). Note: the first commit carries a different model name in the trailer than the later
ones, because the session attribution instruction was applied only after review.

## Data (sha256)
- `submissions/rank_pipeline/rows.jsonl` (gitignored, with programs) 470934312d4ec48042d2efe5aa0513dae8f0d51ace68424bd7dac7c847900782
- `docs/plans/rank_pipeline-data/rows_noprog.jsonl` 5657eb42625f9f8143c9aa3ae3762974afd98fec03e04c707fbc23829375f32f
  (same rows with programs dropped; stages build128, build96, select, lns10, lnsmatch, done; every row has id, split,
  manifest_hash, solver_sha; builds carry virtual, physical, exact_fit, sha, cpu split, wall; select carries the retry
  decision and the sha entering LNS; LNS rows carry entering_sha, hash_ok, before, after, verified, cpu, wall, final_sha)
- `m12.jsonl` 795083b2a004d3afdb0b270d6d2552ba12ebd4b3d7b1c028e44f496344978a87;
  `report.txt` b9f8cf4412cb188ddaff475f2b9f9bc8bd00b563ff70b27fd9e34f057926f01a (report output with all per-ID rows);
  `driver.log` 24eb4e23...
- Manifest hash `a7aa78d8eb7b4b19`. Not recorded: peak live count and rebuilds (only exact_fit is logged).

## Denominators and validation
- 14 of the 37 dev30 IDs run, all complete pairs (2 arms x 2 seeds x identical LNS, plus the equal-total-cost LNS).
  23 IDs not run (budget): the three costliest stressed IDs, `0856, 0239, 0446, 0992` among others, and the rest of
  the both-exact stratum. 0 failures, 0 fallbacks, 0 invalid rows, 0 LNS errors.
- Every selected program and every LNS output was replayed with `check_program`: 0 failures. The sha entering LNS equals
  the selected program's sha on all 84 LNS rows (hash mismatches 0; asserted per row and reported).
- Reference check: every 128 build (and the exact-arm 96 builds present in U7's p96 rows) matches the earlier U7 rows
  by sha on the 14 IDs (mismatches 0), although those rows were produced on a different solver base.
- Zero intervention: the anchor arm equals `construct` / `construct_alt nalt=1` (independent test, not `run_control`
  against itself).
- Selection unit tests cover exact first fit, triggered retry, failed retry, worse retry, tie, 128 failure and no valid
  program. Observed retry outcomes: anchor triggered on 5 IDs (better 3, worse 2), U7 on 4 (better 3, worse 1).
  Triggers differ by arm: anchor non-exact on `0357, 0968, 0494, 0447, 0759`; U7 non-exact on `0751, 0968, 0447, 0759`.

## Headline (U7 minus anchor, physical length, negative = U7 shorter; puzzles as units; seeds averaged)
Bootstrap 2000 resamples over puzzles, seed 0. LNS is wall-limited, so repeated seeds differ.

| stage, all 14 IDs | delta | W/T/L | 95% CI | drop largest win | largest win / loss |
|---|---:|---|---|---:|---|
| before retry (pool 128) | +20 | 7/5/2 | [-95, +167] | +50 | 0494 -30 / 0751 +56 |
| after conditional retry | -19 | 7/4/3 | [-65, +19] | -2 | 0494 -17 / 0751 +6 |
| + identical 10 s LNS, mean of seeds 0,1 | -3.0 | 3/3/8 | [-51, +35] | +10.5 | 0494 -13.5 / 0447 +9.5 |
| + equal total CPU (cheaper arm gets the cost gap as LNS) | -8.5 | 7/1/6 | [-56, +30] | +5.5 | 0494 -14 / 0447 +9.5 |

By stratum (equal total CPU, mean of seeds): stressed (6 IDs) -11.0, 3/0/3, drop largest win +3.0; both-exact (8 IDs)
+2.5, 4/1/3. Identical LNS: stressed -10.5, both-exact +7.5, 1/2/5, CI [+1, +17] (U7 worse). Seed 0 and seed 1 equal-cost
deltas are -10 and -7. The full per-stage, per-seed and per-stratum tables are in `rank_pipeline-data/report.txt`.
The subset over-represents stressed IDs (6 of 14 versus 9 of 37), so these sums are not a dev30 estimate.

Totals over the 14 IDs (physical): anchor 2495 at pool 128, 2471 after retry, 2382.0 after 10 s LNS (2387.5 equal-cost
run); U7 2515, 2452, 2379.0 (2379.0). The anchor equal-cost run is longer than its 10 s run, which shows the LNS noise
level (about 5 on the total) is as large as the effect.

CPU (s, whole process incl. imports and warmup: 1,204.5 for the main run): construction anchor 135.8 (incl. 5 retries),
U7 158.2 (incl. 4 retries), i.e. U7 costs 1.17x. LNS 10 s runs 279 per arm over both seeds. Matched LNS extra: anchor
294.8, U7 50.9. Wall equals CPU within 1%. M12 screen 288.2. Development (tests, smokes, reports) about 60. Estimated
total about 1,550 of 1,800.

## Reading
- Retry does help the raw U7 arm: the 128-pool loss on `0751` (+56) is mostly recovered (+6) and the combined result
  after retry is -19 (7/4/3), as in the earlier post hoc retry. The earlier sign is reproduced before LNS.
- After identical 10 s LNS the gap shrinks to -3 with 3 wins and 8 losses: most of the construction advantage is
  absorbed by LNS (it re-optimises those local differences), and in the both-exact stratum U7 is worse (+7.5).
- Giving the anchor the extra cost as LNS time is a stronger control than the identical-LNS table: the delta is -8.5,
  but it becomes +5.5 after removing the one big win (`0494`, an anchor non-exact allocation where U7 fits exactly),
  and the CI includes zero. The pattern is a few allocation-stress IDs, not a broad shift.
- Strongest cost-matched control is the anchor with conditional retry and the extra LNS time.

## M12 secondary screen (exploratory, 6 IDs, frozen above; LA is `construct_la` K=128 + 10 s LNS seed 0)
| id | v18 incumbent | LA build | LA + LNS | incumbent LNS seed 0 / 1 (same total CPU) | LA CPU build |
|---|---|---|---|---|---|
| 0618 | 110 | 121 | 113 | 110 / 110 | 7.6 |
| 0930 | 80 | 100 | 84 | 80 / 80 | 4.1 |
| 0578 | 124 | 140 | 132 | 124 / 118 | 11.3 |
| 0136 | 142 | 152 | 140 | 142 / 142 | 11.9 |
| 0134 | 26 | 35 | 27 | 26 / 26 | 0.2 |
| 0461 | 28 | 37 | 28 | 28 / 28 | 0.2 |
LA + LNS is strictly shorter than both incumbent seeds on 1 of 6 (0136, 142 -> 140, verified), ties 1, loses 4.
Incumbent LNS (read-only v18) also gained 6 on 0578 seed 1. All incumbents are the already-optimised v18 programs, so this is
a hard control and the 10 s budgets are tiny. One win in six is not a signal. No fresh evidence, 0 failures.
CPU 288 s (whole process, including imports and warmup).

## Decision: DEFER (do not advance)
Against the strongest cost-matched control (anchor + conditional retry + equal-cost LNS), U7 is -8.5 on 14 IDs, but
+5.5 after dropping the largest win, with a bootstrap interval spanning zero and 6 losses to 7 wins; the identical-LNS
comparison is flat to negative. The gain is concentrated in allocation-stress IDs (`0494`, `0357`, `0751` recovery),
which suggests the value is in allocation, not in the selection step. No fresh confirmation is recommended from this
evidence. M12 does not beat the incumbent portfolio at equal CPU (1 of 6).

## Limitations and next steps (recommendations only)
- 14 of 37 IDs, two seeds, wall-limited LNS noise of a few writes per ID; exploratory. The stressed stratum is
  over-represented. Peak live and rebuilds are not logged. The `both` (always 96) control was not run.
- The equal-cost LNS is a fresh, longer run that can come out worse (the longer run was worse than the 10 s run in 13 of 28 matched runs); it is not a min of two runs.
- Next, if the coordinator wants it: run the remaining 23 IDs (about 2,000 CPU s) to settle the sign; add peak-live and
  rebuild logging for the retried IDs; compare the stressed IDs against R8's allocation results before any
  confirmation set is frozen.
