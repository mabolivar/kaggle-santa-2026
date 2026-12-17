# S pilot2: 2x2 allocation comparison (stem `rank_alloc2x2`, issues #6 and #8)

Manifest hash `07e4e410adfb6e1c`. Branch `pilot2/s-alloc2x2`, base `pilot2/manifest` @ `1d770db`. Frozen protocol:
`rank_alloc2x2-protocol.md` (freeze commit `0467978`, amendments before any LNS in the next commit, expansion amendment before any
rest23 LNS). Pre-LNS outcomes were already known when the protocol was frozen (C and R8 data, plus I ran the build stage and
the reproduction checks first); only post-LNS outcomes were blind. Data: `rank_alloc2x2-data/` (c14) and
`rank_alloc2x2-data_rest23/` (expansion): rows without programs, ledgers, `report_*.txt` (all per-puzzle tables, per seed splits).

## Decision
**Weak ADVANCE for R8 `schedule_squeeze` as an allocator patch (not a default change); the post-LNS evidence is two puzzles.**
- Primary B-A (anchor, R8 vs squeeze, both with conditional 96): pre-LNS -30 (c14) and measured CPU -24%. After identical 10 s LNS
  -16.5 (3/9/2, CI [-42, +1.0], -8.0 without the largest win). Equal end-to-end CPU -17.0 (3/10/1). All of it is 0357 (-8.5) and
  0494 (-8.0), the two IDs where A switched to the K=96 DAG and B stayed on the exact 128 DAG; the CI touches zero.
- Secondary D-C (U7): -21.0 (4/10/0, CI [-47.5, -2.0], -8.5 without the largest win), -20.0 at equal CPU. This is the cleaner
  post-LNS signal. D-B (U7 under R8 vs anchor under R8): -6.5, 5/6/3, CI [-27, +15.5]: not distinguishable from zero.
- The expansion gate passed on clause 1 (mechanically, see below). The 3 informative expansion IDs gave B-A +0.5 (identical) and
  -1.5 (equal CPU), D-C -1.5: no confirmation, no contradiction. Fresh-ID confirmation (I's incidence work) is still the next step.

## Guards (step 1)
`pressure_orders` drops incomplete orders and returns `[]` for empty lists (no `min()` of an empty sequence); `schedule_squeeze`
never raises: a failed emission or replay (or no complete order) returns the verified `squeeze` baseline with
`info["failed"]=True`, `info["failure"]`, `used="squeeze-after-failure"`. 5 new tests (`Guards`), 3 of them fail on the old code.
`scripts/rank_schedule.py dev30` rerun: 81 rows, 0 differences in dag/closure/exact/len/rebuilds/peak/order/used/program hashes
(15 non-exact unchanged) -> `dev30_guard_check.json`. Full suite 239 passed, 2 skipped.

## Reproduction (step 3): 0 mismatches
c14: 252 checks (A and C: 128 sha, 128 length, exact flag, selected sha/length, chosen K against C's `rows_noprog.jsonl`; B and D:
`len_new`, program hash and exactness against R8's `dev30.jsonl`). rest23: 230 checks against R8's `dev30.jsonl`. `repro.txt`.
`occupancy_peak` (new column) equals R8's `peak_new` on all 13 pressure-exact rows.

## LNS start behaviour (step 4), read before running
`value_lns._Engine` lifts the program (rebuild writes collapse into one definition), so its starting cost is the closure, not the
program length. A move is accepted only if its own `_schedule` finds a fitting order, and the best state is replaced only on a strict
gain over the best cost, which starts at the closure. At zero moves `best_program()` returns None for every start with rebuild
writes (checked, `lns_start_check.json`), so `improve` keeps the input. So LNS can erase a start's rebuild writes, but only after
it finds a state below the closure; it does not fit the DAG for free at t=0. Only 3 of 56 c14 cells entered LNS with rebuild writes
(A on 0447 and 0759, C on 0759); in all runs from such starts (10 of 102 c14 LNS runs, 8 of 38 rest23 runs) LNS ended below the
start and at or below the closure. On those same-DAG IDs B-A is +-0.5 (0447 -0.5, 0759 +0.5): LNS erases that scheduling effect
within 10 s. The surviving B-A effect is the different-DAG class (below).

## Pre-LNS results (c14, 14 puzzles; never summed across constructors)
| row | sum | W/T/L | 95% CI | without largest win |
|---|---|---|---|---|
| scheduling alone, identical width-128 DAG, B-A | -54 | 5/9/0 | [-112, -10] | -29 |
| scheduling alone, D-C | -91 | 4/10/0 | [-221, -6] | -32 |
| scheduling alone, D-B | -17 | 8/6/0 | [-29, -7] | -12 |
| after conditional retry, B-A | -30 | 4/9/1 | [-64, -3] | -18 |
| after conditional retry, D-C | -28 | 4/10/0 | [-58, -2] | -16 |
| after conditional retry, D-B | -17 | 8/6/0 | [-29, -7] | -12 |
Totals: A 2471, B 2441, C 2452, D 2424 (selected). R8 returned exact programs on every non-exact 128 pool (0 failures, 0 fallbacks).
Structural ties (same program hash entering LNS): B=A 9, D=C 10, D=B 5 of 14 (as expected).
Runtime (pre-LNS CPU, same pool built once, charged as if run alone): A 131.6, B 100.4 (-24%); C 150.6, D 123.6 (-18%).

## After LNS (c14; puzzles are the unit, seeds 0 and 1 averaged, retained lengths; negative = first shorter)
Identical 10 s LNS (matched time):
| comparison | sum | W/T/L | 95% CI | w/o largest win | largest win / loss |
|---|---|---|---|---|---|
| B-A all | -16.5 | 3/9/2 | [-42.0, +1.0] | -8.0 | 0357 -8.5 / 0968 +0.5 |
| B-A stressed (6) / both-exact (8) | -16.5 / 0.0 | 3/1/2 / 0/8/0 | | | |
| D-C all | -21.0 | 4/10/0 | [-47.5, -2.0] | -8.5 | 0447 -12.5 / none |
| D-B all | -6.5 | 5/6/3 | [-27.0, +15.5] | -1.5 | 0494 -5.0 / 0938 +7.5 |
Equal end-to-end CPU (matched CPU):
| comparison | sum | W/T/L | 95% CI | w/o largest win | largest win / loss |
|---|---|---|---|---|---|
| B-A all | -17.0 | 3/10/1 | [-43.0, +1.5] | -7.5 | 0357 -9.5 / 0968 +1.5 |
| D-C all | -20.0 | 4/10/0 | [-45.5, -1.0] | -8.5 | 0447 -11.5 / none |
| D-B all | -6.5 | 7/3/4 | [-28.0, +16.0] | 0.0 | 0494 -6.5 / 0938 +7.5 |
Per seed (identical): B-A -15.0 / -18.0, D-C -19.0 / -23.0. Raw = retained everywhere (LNS never lost to its start). Measured
CPU (pre-LNS + LNS, seed-averaged), identical LNS: A 271.4, B 240.2, C 290.4, D 263.3; equal CPU: 299.3 / 299.0 / 298.8 / 298.7.
Post-LNS totals (mean of seeds, each constructor separately): A 2382.5, B 2366.0, C 2380.5, D 2359.5 (identical).
B-A by what A entered LNS with (descriptive, declared before LNS): same 128 DAG (0447, 0759) 0.0, 1/0/1; different DAG via the K=96
retry (0357, 0968, 0494) -16.5, 2/0/1; structural ties (9) 0. D-C: same 128 DAG (0759) -1.5; different DAG (0751, 0968, 0447)
-19.5, 3/0/0; ties (10) 0. Per-puzzle table with both seeds is in `report_c14.txt`.

Reuse accounting (owner's rule: reuse only for identical program, seed, configuration and allocated LNS budget; budgets quantised to 0.5 s):
- c14, 56 cells: 30 equal-CPU cell jobs reused the identical-LNS 10 s run, 14 because the cell was the puzzle's most expensive (zero
  extra time by definition) and 16 because the gap quantised to 0 (< 0.25 s). The other 26 got fresh longer runs.
- Cells with the same program hash but different budgets, hence separate runs: 9 cell pairs on 3 puzzles (0864 and 0275: A,B with
  12.5 / 12.0 s against C,D with 10 s; 0968: B 17.5 s against D 15 s). Structural ties under identical LNS share one run; under equal CPU they
  share only when the budget is equal. rest23: 0856 A/C (14 vs 10 s) and B/D (40 vs 39 s) are the same case.
- Quantisation of the extra seconds to 0.5 s was decided after seeing the build CPU and before any LNS (it only stops timer noise
  splitting identical jobs). A fresh longer run can come out worse than the 10 s run; it is never best-of.

## Expansion gate and rest23
`gates.expansion` clause 1 on c14: identical B-A sum -16.5 < 0; wins 3 > losses 2; without the largest win -8.0 < 0; equal-CPU B-A
-17.0 <= 0 -> **passes**. Clause 2 false (B cheaper on every retried ID, but B-A is positive for some seed on 0968).
- rest23 (23 IDs) was built pre-LNS (230 reproduction checks, 0 mismatches). Only 0446, 0856, 0992 have B != A (and D != C); the other
  20 enter LNS with identical programs for B vs A and D vs C, so those differences are 0 by construction and were not run
  (D-B on them is unmeasured). Pre-LNS over all 23: scheduling alone B-A -39 (3/20/0), D-C -47, D-B -19 (10/11/2); after retry B-A -33,
  D-C -21, D-B -19; pre-LNS CPU A 252.3 / B 209.0 / C 286.0 / D 237.9.
- LNS on the 3 informative IDs: B-A +0.5 identical (1/1/1), -1.5 equal CPU; D-C -1.5 / -2.5; D-B +2.0 / +2.0. Wins vanish after LNS on
  0446 and 0856 (B on 0856 is 1 worse than A after LNS; on 0446 pre-LNS B-A was -16). Runtime: B is 17% cheaper than A pre-LNS over all 23 (209.0 vs 252.3 CPU-s) and 32% cheaper end-to-end on
  these 3 (91.8 vs 135.2), reported separately from length. Combined informative c14 + rest23 (17 puzzles): B-A identical -16.0.

## CPU ledger (whole-process CPU, `ledger.jsonl` in both data dirs)
| phase | CPU-s |
|---|---|
| c14 builds (14 puzzles, both constructors, retries, warm-up) | 304.4 |
| c14 LNS jobs / process overhead | 1,226.7 / 27.3 |
| development, tests (estimates; full pytest 145) | 165.0 |
| **c14 total** | **1,723.4** (of 2,700) |
| rest23 builds, whole-process | 1,622.7 (real build CPU 538.3; about 1,084 was my warm-up error) |
| rest23 LNS jobs / overhead | 605.7 / 1.3 |
| **expansion total** | **2,229.7** |
| **grand total** | **3,953** |
The warm-up error: each build command warmed numba on its own puzzle at K=8, which was very costly on 0239 (387 s process) and 0856
(648 s); fixed to the cheap `scored_0021` for the later commands. Budget: the expansion alone (2,230) exceeds its 2,000 by 230; I read
the allowance as pooled (2,700 + 2,000 = 4,700; 3,953 used) and flag this. Not run for budget: LNS on the 20 structural-tie IDs.

## Limits and next steps
- 14 exposed IDs with 6 stressed, 2 seeds, wall-limited LNS noise of a few writes per puzzle: the post-LNS B-A rests on 0357 and 0494.
- Pre-LNS B-A is larger and certain (deterministic, reproduces R8 exactly), but LNS absorbs most of it, as it did for U7-vs-anchor in C.
- The 96-retry selection by A (not the scheduler alone) accounts for the post-LNS B-A: when A's retry picks a different DAG, LNS keeps that
  difference; when A keeps the unscheduled 128 DAG, LNS erases it.
- Next: fresh-ID confirmation of how often 128 non-exact pools occur (I), then the allocator patch as default for the anchor with the
  conditional retry only if R8 misses; D-C suggests the same patch helps U7 more.
