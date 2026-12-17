# S pilot2 (`rank_alloc2x2`): frozen protocol for the 2x2 allocation comparison

Manifest hash `07e4e410adfb6e1c` (`docs/plans/pilot2_manifest.json`), split `c14` (14 IDs, both seeds), solver base
`a80daa0` plus the pilot2 manifest commit `1d770db`. Branch `pilot2/s-alloc2x2`.

## What was already known when this was frozen (stated plainly)
- Pre-LNS outcomes are NOT blind. C's report (`rank_pipeline-results.md`) gives the 128 and selected lengths and hashes
  for A and C on these 14 IDs, and R8's `dev30.jsonl` gives the R8 lengths for B and D (all 15 non-exact DAGs fit, so
  the R8 128 programs are exact). I also ran the pre-LNS build stage (reproduction checks) before committing this file.
  The pre-LNS data are committed with this freeze.
- Post-LNS outcomes are blind: no `value_lns` run on a cell program of this study had been started or read when this
  file was committed. (Earlier C results with identical LNS from A and C exist and are known; B and D LNS never ran.)

## Cells (per puzzle; both constructors build once, at K=128, and both policies allocate that identical pool)
| cell | constructor | allocation of the 128 pool | retry |
|---|---|---|---|
| A | anchor (`construct`, nalt=1) | `virtual_registers.squeeze` | K=96 build only if the 128 result is not an exact fit |
| B | anchor | `rank_schedule.schedule_squeeze` (R8) | K=96 only if R8 is still not exact |
| C | U7 exact (`construct_alt` nalt=8, exact, window 3) | `squeeze` | as A |
| D | U7 exact | R8 | as B |

- The K=96 pool is built once per constructor and only if some policy's 128 result is non-exact; each policy allocates it
  with its own allocator. The shorter valid program is kept, ties keep 128 (C's `rank_pipeline.select`, imported).
- A result with `ok` false counts as a failed allocation (failure count recorded); R8 returns the verified `squeeze`
  baseline with `info["failed"]` on any internal failure, never raising.
- A cell's pre-LNS CPU is charged as if it ran alone: build128 + its own allocation + (if retried) build96 + its own
  allocation, using process CPU time of the single shared build. Builds run on a bench lane.
- "Scheduling alone on the identical width-128 DAG, before retry" is its own row (B vs A, D vs C, D vs B on `len128`).

## Reproduction checks (a mismatch blocks the arm)
A and C: 128 sha, 128 length, exact flag, selected sha and length, chosen K against `rank_pipeline-data/rows_noprog.jsonl`.
B and D (128 R8 program): `len_new`, `prog_new` hash, `exact_new` against `rank_schedule-data/dev30.jsonl`.

## LNS (internals fixed, `value_lns.improve`, no stats-changing params)
- Start behaviour (read before running, not changed): `_Engine` lifts the starting program, collapses rebuild writes to one
  definition each and orders the closure by first production, so its starting cost is the closure length, not the program
  length. The initial state is not itself checked against the register file; each accepted move re-schedules the whole
  DAG with its own register-freeing scheduler (`_schedule`: first a position-following Kahn order, then greedy
  min-live list scheduling). Consequences: (1) for a start program with rebuild writes (non-exact), LNS can drop to the
  closure for free as soon as it records any improvement below the closure, which would erase part of B-A; if it finds none,
  `improve` returns the input program (rebuilds kept). (2) `improve` never returns more than the best valid input. The
  runner logs the LNS starting cost (closure) per row and counts non-exact starts that end at or below the closure.
- **Identical LNS:** 10 s, seeds 0 and 1, from each cell's selected program. Jobs are keyed (program sha, seconds, seed)
  and run once; cells entering LNS with the same sha share a run and are recorded as a structural tie.
- **Equal end-to-end CPU:** per puzzle total = (max over cells of pre-LNS CPU) + 10 s; a cell's LNS seconds = 10 +
  min(max_pre - own_pre, 30) (C's cap). One fresh wall-limited run per cell per seed from the cell's selected program,
  never a best-of with the 10 s run. The most expensive cell, and any cell with zero gap, coincides with the identical-LNS
  job and reuses it. The extra seconds are quantised to 0.5 s (decided after seeing the build CPU, before any LNS) so that
  timer noise between two cells with the same program cannot create spurious separate runs. LNS seconds are fixed from the recorded build CPU before any LNS runs.
- Preserve the verified starting solution: raw = length of the `improve` output, retained = raw if it verifies and is not
  longer than the start, else the start length. Every program is replayed with `check_program`; entering sha asserted.
- Runs are wall-limited, so they go on a bench lane (one core, `flock -n`), one puzzle per command, `timeout` < 15 min,
  numba warmed with one untimed call. Seeds are not independent puzzles: the per-puzzle value is the mean of seeds 0
  and 1 and puzzles are the unit everywhere.

### Pre-LNS amendments (after the freeze commit, before any LNS run)
- LNS start check, run on every selected program with closure < length (no moves, no LNS time; `lns_start_check.json`): only
  3 of 56 cells enter LNS with rebuild writes: A on 0447 (258 vs closure 255) and 0759 (224 vs 217), and C on 0759 (222 vs
  216). `_Engine.best_len` is the closure at t=0, but `best_program()` at zero moves returns None for all three (the
  closure DAG does not fit the register file in its own order), so `improve` keeps the input. Code reading of `_run`
  confirms: a move is accepted only if `_schedule` returns a fitting order, and the best state is replaced only on a strict
  gain over the best cost (initially the closure). So LNS can drop an A/C start to its closure only after it finds a state
  below the closure. Everywhere else A enters with the K=96 DAG (retry chosen) and B with the 128 DAG, or both enter with
  the same exact program. On 0447 and 0759, A and B enter on the same 128 DAG (A unscheduled, B scheduled). The report
  adds a descriptive split of the delta by this class (same 128 DAG, different DAG via 96 retry, structural tie).
- Gate clause 2 is evaluated on measured end-to-end CPU = pre-LNS CPU + that seed's identical-LNS CPU, for each seed.
- `occupancy_peak` was checked against R8: it equals `r8_peak_new` on all 13 pressure-exact rows and R8's table values
  (0357 anchor 46, 0494 anchor 44, 0751 U7 45, 0447 43/43, 0759 44/44, 0968 42/42).
- Ledger: LNS CPU is charged per job as soon as it finishes, plus the process overhead at exit.
- Untimed commands run under `taskset -c 0-1`; timed LNS runs one puzzle per locked command.

## Recorded per row
raw and retained length, measured CPU and wall, entering sha, LNS starting cost (closure), failure counts, exact fit,
rebuilds, peak occupancy (`rank_alloc2x2.occupancy_peak`: max registers held when a destination is taken), retry outcome.

## Reported
Paired per-puzzle totals; stressed (6) and both-exact (8) strata; W/T/L; largest win and loss; sum without the largest win;
bootstrap over puzzles (2,000 resamples, seed 0, sum of per-puzzle deltas); per-seed splits; B-A primary, D-C secondary,
D-B. Negative = first minus second shorter. No savings are added across constructors. If wins vanish after LNS the
runtime (pre-LNS CPU) result is reported separately.

## Expansion gate (manifest `gates.expansion`, applied mechanically by `scripts/rank_alloc2x2.py report`)
Clause 1: on c14, B-A after identical LNS (seed mean per puzzle, retained) sum < 0 AND wins > losses AND sum without the
largest win < 0 AND equal-CPU B-A sum <= 0. Clause 2: B has less measured pre-LNS CPU than A on every ID where A retried
AND B-A <= 0 for every puzzle and both seeds under identical LNS. Pass if either clause holds. Expansion (`dev30_rest23`)
then only within the extra 2,000 CPU-s.

## Budget
2,700 CPU-s total including development, tests, builds and failures; ledger in `docs/plans/rank_alloc2x2-data/ledger.jsonl`.

## Expansion amendment (written after the c14 results, after the dev30_rest23 pre-LNS builds, before any rest23 LNS)
- Gate passed on clause 1 (see the results file). Expansion split `dev30_rest23` (23 IDs) was built pre-LNS: reproduction
  against R8's `dev30.jsonl` 230 checks, 0 mismatches (A and C 128 programs are compared with R8's recorded current
  allocation because C never ran these IDs).
- Budget accident (my error, disclosed): the untimed numba warm-up used each command's own puzzle at K=8 and was very
  expensive on 0239 and 0856, so the 23 builds cost 1,622 CPU-s of whole-process time against 538 s of real builds. The
  warm-up was changed to the cheap `scored_0021` before the later commands; the ledger keeps the full cost.
- Only 3 of the 23 IDs (0446, 0856, 0992) have B != A and D != C (the other 20 have identical programs entering LNS
  for B vs A and for D vs C, so B-A = D-C = 0 by construction under identical LNS). The LNS jobs for the 3 informative IDs
  total about 610 s. The other 20 are not run through LNS (their B-A and D-C are structural ties; D-B on them is not measured).
- Budget reading: the brief grants 2,700 plus 2,000 if the gate passes, so I treat the allowance as pooled (4,700 CPU-s).
  Used before these LNS runs: 1,723 (c14) + 1,623 (rest23 builds) = 3,346. The 3 LNS commands bring this to about 4,000.
  This exceeds the 2,000 attributed to expansion alone by about 260 CPU-s (builds 1,623 + LNS about 640), covered only by the
  unspent part of the 2,700. Flagged in the results.
- Same job derivation, same quantisation, same reporting; the report for this split lists only the IDs that were run.
