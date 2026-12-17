# pilot3 N: no-retry control (stem `pilot3_retry`, issues #6 and #8)

Manifest hash `39b05cb02807b42c`. Branch `pilot3/n-retry`, base `pilot3/manifest` @ d1e1732 (solver base `pilot2/integration` 4f6f26a).
Frozen protocol `pilot3_retry-protocol.md` (commit fa099f0, committed before any build or LNS outcome; pilot2 A/B results were already known and
are stated there). Data: `pilot3_retry-data/` (rows without programs, ledger, `report_c14.txt` with every table and per-seed split, `repro.txt`, `plan_after.txt`).

## Commands
`PYTHONPATH=src python3 scripts/pilot3_retry.py build` (taskset 0-1) -> `repro` -> `plan` -> `lns --max-secs 780` under
`flock -n bench3.lock taskset -c 3` (lane 2 was busy) -> `report`, `export`. Tests: `PYTHONPATH=src python3 -m pytest tests/test_pilot3_retry.py` (11 pass: exact fit, forced
rebuild, rejected retry A=N, failed allocation, stale cache key, same input with different budgets, unclean rows, advance rule).
Versions: python 3.13, numba 0.68.1, 1 thread. LNS behaviour id `8ee7858127a14810` (value_lns, path_relinking, verify, io, rank_pipeline,
rank_baseline) is byte-identical at pilot2's base a80daa0 and HEAD, so pilot2 rows are admissible under the reuse rule.

## Decision (plan's advance rule, applied literally)
**The literal rule is met, but weakly: advance R8 only as a score hypothesis, not a default, and the evidence is inconclusive.**
- R-N at matched total CPU: sum -2.0 over 14 puzzles, W/T/L 3/11/0, CI [-4.5, +0.0], -1.0 without the largest win (0357), no invalid rows for R
  (0 failed allocations, 0 unverified, 0 hash mismatches) -> all three clauses hold. Per seed: -3.0 and -1.0.
- Against that, the primary identical-10 s R-N is +1.0 (2/9/3, CI [-1.5, +4.0]); the sign differs between the two designs, and every non-zero R-N
  difference is 0.5-2 writes on five reordering puzzles (0357, 0494, 0968, 0447, 0759), i.e. the size of the run-to-run LNS noise. It is a
  coin-flip-sized effect, not evidence of a score gain. The other nine puzzles enter LNS with identical programs (structural ties).
- **N matches R and N beats A** (the plan's second branch): N-A is -17.5 identical (CI [-45.5, +2.0], 2/11/1, -8.0 without the largest win) and -20.0 at matched CPU
  (CI [-48.5, -0.5], 4/9/1, -10.5 without the largest win). So the simpler no-retry evaluation is the thing to prioritise.
- **Attribution of pilot2's B-A.** R-A reproduces it (-16.5 identical, 3/9/2, -22.0 matched). It comes from removing the retry, not from scheduling:
  all of it sits on the three IDs where A replaced the 128 DAG by the K=96 DAG (0357, 0494, 0968: N-A -17.5 of -17.5). On the reordering-only IDs (same DAG)
  R-N is +1.0 identical and -2.0 matched. The runtime finding stays separate: R8 and squeeze cost the same pre-LNS (N = R = 102.3 CPU-s over 14 IDs);
  dropping the conditional retry saves 30.2 s (A 132.5).
- No default decision from C14; 14 exposed IDs, 5 informative for R-N, 3 for N-A.

## Reproduction (56 checks, 0 mismatches, `repro.txt`)
A selected sha and chosen K, N (= squeeze 128 program) and R (= R8 128 program) against pilot2's rows: all equal. R8 returned an exact fit on every c14 pool (no residual retry,
no R8 failure), so R equals pilot2 B everywhere and the question "R8 still misses" never arises on c14. N is non-exact (rebuilds) on 0357 (15), 0494 (25), 0968 (4), 0447 (3), 0759 (7).

## Pre-LNS rows and input classes (full per-arm table with len, exactness, chosen K, closure, rebuilds, start cost, CPU, shas and DAG ids in `report_c14.txt`)
Selected lengths (A / N / R): 0357 263/268/253, 0494 261/274/249, 0968 181/187/183, 0447 258/258/255, 0759 224/224/217; the other 9 IDs are identical for all three.
- Unchanged inputs (same program entering LNS): R-N on 9 IDs; N-A on 11 (A kept 128 after a worse retry on 0447, 0759, or did not retry); R-A on 9.
- Reordering of a common DAG: R-N on 0357, 0494, 0968, 0447, 0759; R-A on 0447, 0759.
- Replacement DAGs: N-A and R-A on 0357, 0494, 0968 (A chose the K=96 DAG).
Class tables are in `report_c14.txt` (R-N reordering: identical +1.0, matched -2.0; N-A replacement: -17.5 / -18.5; R-A replacement -16.5 / -20.5).

## After LNS (retained verified length, seeds 0 and 1 averaged per puzzle, first minus second)
| design | contrast | sum | W/T/L | 95% CI | w/o largest win | largest win / loss |
|---|---|---|---|---|---|---|
| identical 10 s (primary) | R-N | +1.0 | 2/9/3 | [-1.5, +4.0] | +1.5 | 0968 -0.5 / 0494 +1.0 |
| | N-A | -17.5 | 2/11/1 | [-45.5, +2.0] | -8.0 | 0494 -9.5 / 0968 +1.0 |
| | R-A | -16.5 | 3/9/2 | [-42.0, +1.0] | -8.0 | 0357 -8.5 / 0968 +0.5 |
| matched total CPU | R-N | -2.0 | 3/11/0 | [-4.5, +0.0] | -1.0 | 0357 -1.0 / 0751 +0.0 |
| | N-A | -20.0 | 4/9/1 | [-48.5, -0.5] | -10.5 | 0357 -9.5 / 0968 +0.5 |
| | R-A | -22.0 | 4/10/0 | [-52.5, -1.0] | -11.5 | 0357 -10.5 / 0751 +0.0 |
Raw equals retained everywhere (LNS never lost to its start; 0 re-verification failures of the 26 measured outputs). Matched-CPU budgets: budget = max pre-LNS + 10 s;
A keeps 10 s everywhere, N and R get 14.5-17 s on the five IDs where A retried (0357 17.0, 0494 16.0, 0968 14.5, 0447 16.5, 0759 16.0) and 10 s elsewhere. N and R have
identical logical pre-LNS CPU, so R-N at matched CPU is also a same-seconds contrast with 4.5-7 s longer LNS.
Per-puzzle seed rows, per-seed splits and raw tables: `report_c14.txt`. Totals (mean of seeds, 14 IDs): see per-puzzle table there.

## Cached versus measured, and CPU
- 168 LNS rows needed (3 arms x 2 kinds x 2 seeds, shared where program, seconds and seed coincide). 142 rows are cached pilot2 rows (identical puzzle, program sha, `improve(time_limit, seed)`
  config, seed, seconds and LNS-behaviour id); 26 were measured here. The report table marks each cell c (cached) or m (measured): measured = N identical and matched on 0357, 0494, 0968, plus matched N and R on 0447, 0759 and
  matched R on 0357, 0494, 0968. N on 0447/0759 identical reuses A's rows (same program), and R identical reuses pilot2 B rows, so R-N identical compares a cached R draw with a freshly measured N draw on 0357, 0494, 0968
  (LNS is wall-limited, so these are independent draws from the same procedure, not replays). Same program with different seconds (N vs A on 0447/0759 matched; 0357 N 17 s vs A 10 s) was always re-measured.
- Logical CPU (pre-LNS + LNS, cached rows at their original CPU, seed-averaged, 14 IDs): A 272.3 (both designs); N 242.1 identical / 272.0 matched; R 242.1 / 272.0.
- **Actual CPU ledger: 539.4 of 1,800** (build 133.1 incl. numba warm-up on scored_0021, LNS jobs 379.1, LNS process overhead 12.2, dev/tests estimate 15.0). Full grid fit, so coverage is complete: 14 of 14 IDs, 0 missing cases.

## Limits
14 exposed IDs; only five have any R-N difference and three any N-A difference, all driven by 0357 and 0494 for N-A. Cached A/B rows were produced in pilot2 under different machine load; cached rows have no stored
program, so only the original run's verified flag backs them. The matched-CPU R-N effect (-2.0) is within wall-clock LNS noise (per-seed splits -3.0 and -1.0, and the identical design gives +1.0).
Reserved and exposed-for-incidence IDs were never loaded; no default changes, no submissions, nothing posted on GitHub.
