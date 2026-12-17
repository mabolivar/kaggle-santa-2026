# R8 rank_schedule: pressure-aware scheduling on frozen arithmetic DAGs (pilot)

Branch `pilot/r8-schedule`, base `6bb6cb3` (solver base `2c0e60a`). Manifest hash `a7aa78d8eb7b4b19`. Deterministic
(no stochastic seed except fixed restart seeds 0/1/2). 4 vCPU, one thread, Python 3.13.

**Decision: ADVANCE (as an allocator patch to evaluate in C / the integration branch, not a default change).**
Basis: the plan's gate is "multiple puzzles improve after retry at matched cost". On the 37 exposed dev30 IDs the
pressure-aware allocator beats conditional retry (cond96) on 7 puzzles (anchor arm) and 6 puzzles (U7 arm), with no
loss in the U7 arm and one 2-instruction loss in the anchor arm. It costs 0.28 CPU-s in total against 184 CPU-s of
96-wide rebuilds. On the training fixtures it removes all 70 rebuild writes of practice_0135 U7; 31 of 32 unique non-exact DAGs
(13 dev30 + 19 R5 fixtures) and 6 of 6 extra R3 forks fit exactly, i.e. 37 of 38. Evidence limits: dev30 is previously exposed (diagnostic only); a single heuristic
failure is preserved below as unknown, not impossible.

## What was built (opt-in, nothing else changed)

`src/santa/rank_schedule.py`:
- `recover_dag`: the reachable definitions of a physical program (`path_relinking.lift`). A rebuilt value keeps its
  recipe, so the lifted table is the whole closure. Verified: re-running `squeeze` on every recovered DAG reproduces
  the recorded length and closure (81/81 dev30 rows). All 15 non-exact dev30 (puzzle, arm) cases were additionally rebuilt with the real construction
  (`run_loop`, real `pool.pos`): the DAG hash is identical to the recovered one in 15/15, and the raw length, new length
  and peaks are identical, so the lifted DAGs and their `pos` do not change any number (`dev30_rebuild.jsonl`).
- `list_schedule`: greedy list scheduling. Among ready operations take lowest register demand at the step
  (live - operands retired at last use + 1), then lowest net change in live values (retire final uses), then source
  position. Also `dfs_schedule` (Sethi-Ullman-style) and seeded randomised restarts (frozen 40, tried only when the
  deterministic ones miss). Peaks use `rank_physical.peak_live` (exact mirror of `emit`).
- `schedule_squeeze`: zero intervention if `squeeze` already fits exactly (returns that very program). Otherwise a
  pressure order that fits gives an exact program with no rebuilds. If none fits, the shorter of the existing squeeze
  fallback and Belady on the best pressure orders is returned. By construction never longer than `squeeze`.
- `peak_lower_bound`: a sound bound (tested exhaustively on small DAGs) for "no order fits without rebuilds". It is
  weak here (7 to 14 against peaks of 40 to 50), so it certifies nothing on real DAGs.

Held fixed: recipes, dependencies, starts, outputs, last-use overwrite semantics, pool width. Not implemented (reserved):
exact scheduling, rematerialisation.

## Reproduce

```bash
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
taskset -c 0-1 python3 -m pytest -q tests/test_rank_schedule.py          # 6 tests
taskset -c 0-1 python3 scripts/rank_schedule.py dev30                    # ~1 s, no construction
L="flock -n /home/user/wt3/bench2.lock taskset -c 2"                     # or bench3 / core 3
$L python3 scripts/rank_schedule.py dev30_96                             # 8 anchor K=96 builds, 83 CPU-s
$L python3 scripts/rank_schedule.py fixtures                             # 20 rebuilds, 221 CPU-s
$L python3 scripts/rank_schedule.py dev30_rebuild                         # confirmation, 199 CPU-s
$L python3 scripts/rank_schedule.py r3forks                                # 7 forks, 93 CPU-s
$L python3 scripts/rank_schedule.py counterexample                       # 16 CPU-s
taskset -c 0-1 python3 scripts/rank_schedule.py report                   # writes summary.json
```

Outputs `docs/plans/rank_schedule-data/` (sha256):

| file | sha256 |
|---|---|
| dev30.jsonl | b8832f499ba489781d0397dd21adde1fddd9c3bfa77624fcf2e59ddc88a0c7e7 |
| dev30_96.jsonl | c6e3818820c41cbd4ba85cee2201587898cff17929c008b02891d851ba2cda3a |
| fixtures.jsonl | 1a1e6b9e8d89643eaf4b34f35a223c6d2522e9b7c6f0644414c9ac1c299fd636 |
| counterexample_practice_0003_d27_alt1.json | fbfd68109842bc03feb819772884b86fa645470fe20a8208d66896eb927609d5 |
| dev30_rebuild.jsonl | 1953f14c5554ddbd141ffbd058d42d584366d0897d23d9126f3c754f764f1964 |
| r3forks.jsonl | b7bd28f5169a2d527aff5408c10ff6484502217034ad92faa36d548ec81b274a |
| summary.json | 1bbcb00a9dc185fdd5ca2e581f0fcf66abf8b270d5283b98363a7aa7430dccd6 |
| ledger.jsonl (hash as of this commit) | 73d59d6d51ceb3558186acd3b1c93390c966358ab288965e0c1343f2157c1d9d |

Rows carry puzzle, arm, DAG hash, closure, current length/rebuilds/peaks per realise order, new length/peak/order,
programs hashes, CPU, and the retry baselines. Seeds: none needed (deterministic); restarts use seeds 0 (default), 1, 2.

## Inputs and subset (exhaustive over the sources, not pre-registered)

- **dev30 (diagnostic only, no construction):** all 37 `dev30_diagnostic` IDs, two arms each: control (anchor K=128
  nalt=1) and `alt-exact-K8` (U7: nalt=8 exact window 3, K=128), DAGs recovered from the physical programs in the
  local U7 rows file, then the 15 non-exact cases rebuilt to confirm (199 CPU-s). 74 DAGs + 7 U7 K=96 programs as cond96 baselines. For the
  8 non-exact anchors the K=96 anchor was built (`run_loop(K=96, nalt=1)`, 82.6 CPU-s). The reserved 100 IDs were never
  selected or evaluated (the scored CSV is filtered to the dev30 IDs on load).
- **Fixtures (training/practice, rebuilt deterministically):** practice_0135 U7 (R5's 378-instruction case),
  practice_0002 and practice_0003 anchors, and every non-exact non-anchor fork in R5 `forks.jsonl` (9, pilot) and
  `stress/forks.jsonl` (8). 20 rebuilt, 19 unique DAGs after hashing (0002 d25 alt2 has the same DAG as the 0002 anchor). Every rebuilt DAG reproduces R5's closure, physical length and
  program hash (20/20 each, `prog_cur == r5_prog`).
- **R3 extra forks (7).** Reconstructed by replaying `rank_plans.window_for` (nalt=8, exact, window 3) at
  `snapshot_at`, matching the R3 row's action hash, then `continue_from(forced={"defs": ...})`: 7/7 matched and all 7
  reproduce R3's physical length. One (0060 d3, 235 vs 236 virtual) is exact (the virtual count includes a dead
  definition), so 6 are non-exact. Results in `r3forks.jsonl` (below).
- Forks have no cond96 baseline (neither R5 nor R3 built them); only whole-program baselines exist.
- The subset was not pre-registered: selection was exhaustive (all 37 dev30 IDs, every non-exact R5 fork, all R3
  non-exact forks), and the scheduler was not changed after the first dev30 results (`list_schedule` tie rules and the
  restart count are as first written).
- Only non-exact DAGs can change; exact ones are returned unchanged (tested, and 0 differences on all exact dev30 DAGs).

## Results: dev30 (37 puzzles, both arms; lengths are pre-LNS construction+allocation)

Non-exact before: 8 anchors, 7 U7 programs (15 (puzzle, arm) cases, 13 unique DAGs: the 0856 and 0968 anchor and U7 DAGs are identical). After: **all 15 fit with zero rebuilds**
(`new` = closure). Zero-intervention check: identical program on every DAG that already fit.

| comparison (paired by puzzle) | n | base sum | new sum | delta | W/T/L | without largest win | 95% CI of sum (puzzle bootstrap) | largest win / loss |
|---|---|---|---|---|---|---|---|---|
| anchor: new vs raw squeeze | 37 | 6,367 | 6,274 | -93 | 8/29/0 | -68 | [-168, -30] | 0494 -25 / none |
| **anchor: new vs cond96** | 37 | 6,337 | 6,274 | -63 | 7/29/1 | -47 | [-116, -18] | 0446 -16 / 0968 +2 |
| U7: new vs raw squeeze | 37 | 6,376 | 6,238 | -138 | 7/30/0 | -79 | [-288, -32] | 0751 -59 / none |
| **U7: new vs cond96** | 37 | 6,287 | 6,238 | -49 | 6/31/0 | -37 | [-93, -12] | 0447 -12 / none |
| U7 new vs anchor new (arm comparison) | 37 | 6,274 | 6,238 | -36 | 18/17/2 | -31 | [-56, -18] | 0494 -5 / 0446 +3 |
| U7 new vs anchor cond96 (strongest previous anchor) | 37 | 6,337 | 6,238 | -99 | 21/14/2 | -82 | [-153, -51] | 0494 -17 / 0968 +2 |
| (before) U7 raw vs anchor raw | 37 | 6,367 | 6,376 | +9 | 17/16/4 | +39 | [-109, 157] | 0494 -30 / 0751 +56 |
| (before) U7 cond96 vs anchor cond96 | 37 | 6,337 | 6,287 | -50 | 18/15/4 | -33 | [-99, -7] | 0494 -17 / 0447 +6 |

The raw baseline is the existing `squeeze` on the same DAG; cond96 is "keep the shorter of the 128 allocation and the
K=96 build" applied only after a non-exact allocation (U7 uses the 7 recorded K=96 programs, one per non-exact U7 DAG). The cond96 loss on 0968 is arithmetic: the 96-wide anchor has 181
values against 183 on the 128 DAG, so a retry after the new allocator ("new then cond96") would still be worth 2 there;
that combination never fires because the new allocator is always exact. Savings are not additive with LNS (not run).

Non-exact programs (arm: closure, raw -> new, rebuilds removed, peak min of existing orders -> new, cond96):

| puzzle | arm | closure | raw | new | rebuilds removed | peak old -> new | cond96 |
|---|---|---|---|---|---|---|---|
| 0357 | anchor | 253 | 268 | 253 | 15 | 49 -> 46 | 263 |
| 0446 | anchor | 280 | 296 | 280 | 16 | 49 -> 45 | 296 |
| 0446 | U7 | 283 | 294 | 283 | 11 | 49 -> 44 | 292 |
| 0447 | anchor | 255 | 258 | 255 | 3 | 49 -> 43 | 258 |
| 0447 | U7 | 252 | 274 | 252 | 22 | 50 -> 43 | 264 |
| 0494 | anchor | 249 | 274 | 249 | 25 | 51 -> 44 | 261 |
| 0751 | U7 | 235 | 294 | 235 | 59 | 52 -> 45 | 244 |
| 0759 | anchor | 217 | 224 | 217 | 7 | 50 -> 44 | 224 |
| 0759 | U7 | 216 | 222 | 216 | 6 | 50 -> 44 | 222 |
| 0856 | anchor = U7 (same DAG) | 243 | 255 | 243 | 12 | 50 -> 47 | 255 |
| 0968 | anchor = U7 (same DAG) | 183 | 187 | 183 | 4 | 49 -> 42 | 181 anchor / 184 U7 |
| 0992 | anchor | 296 | 307 | 296 | 11 | 50 -> 47 | 301 |
| 0992 | U7 | 293 | 317 | 293 | 24 | 49 -> 45 | 293 |

Per-puzzle aggregation counts each (puzzle, arm) once; the 0856 and 0968 arms share one DAG, so "puzzle" counts above
treat them as one result per arm, not independent evidence.

## Results: training fixtures (practice puzzles, 19 unique DAGs)

18 of 19 fit exactly (new = closure, no rebuilds). Savings against raw squeeze, summed per puzzle over unique DAGs:
0135 -70, 0002 -94 (anchor -37, three forks), 0003 -67, 0012 -103 (7 forks), 0023 -15, 0046 -2. These are
state-level opportunity over distinct forks, not program savings.

| case | closure | raw | retry baseline | strongest anchor | new |
|---|---|---|---|---|---|
| practice_0135 U7 | 308 | 378 (70 rebuilds) | 320 (cond96) | 313 | **308** (ceilings 70 / 12 / 5 all reached) |
| practice_0002 anchor | 235 | 272 (37) | 249 (cond96) | own anchor | **235** (-14 vs cond96) |
| practice_0003 anchor | 257 | 277 (20) | 268 (cond96) | own anchor | **257** (-11 vs cond96) |

Against R5's best exact forks (hindsight, different DAGs): 0002 236 and 0003 253. The new 0002 anchor (235) is below
the best fork, the new 0003 anchor (257) is above it; this says nothing about construction choices. Peak live drops 50 -> 43 (0135 U7),
50 -> 45 (0002), 51 -> 48 (0003 anchor).

### R3's extra forks (6 non-exact of 7, replayed)

| puzzle d | closure | raw | new | peak old -> new |
|---|---|---|---|---|
| 0046 d3 | 253 | 279 | 253 | 49 -> 42 |
| 0058 d3 | 234 | 241 | 234 | 49 -> 46 |
| 0135 d20 | 310 | 331 | 310 | 50 -> 46 |
| 0060 d3 (2 forks) | 236 / 234 | 260 / 249 | 236 / 234 | 49 -> 43 / 47 |
| 0060 d18 | 237 | 248 | 237 | 49 -> 44 |

## Verdicts on every non-exact DAG (dev30 13 unique, R5 fixtures 19, R3 forks 6 = 38)

| verdict | count |
|---|---|
| fits without rebuild after pressure-aware scheduling | 37 |
| certified no-rebuild miss (lower bound > 48) | 0 |
| unknown (heuristic misses; falls back to the existing result with rebuilds, i.e. recomputation) | 1 (0003 d27 alt1, 277) |

## Counterexample (preserved, smallest non-fitting DAG; unknown, not impossible)

`counterexample_practice_0003_d27_alt1.json` (257 defs, DAG hash dd7fa7b92a530129): existing orders need 52 live
values, best pressure order 49 (1 over), the existing fallback gives 277 (20 rebuilds) and the new allocator returns
the same 277. 1,000 randomised restarts (2.6 CPU-s) still give 49. The lower bound is 10, so this is **unknown**:
neither a certified no-rebuild miss nor a demonstrated need to recompute. Its sibling action alt2 on the same state
fits at peak 48.

## Correctness validation

- Every program (current and new, 81 dev30 + 15 rebuilt dev30 + 20 fixtures + 7 R3 forks + 8 K=96 builds) re-checked with `check_program`: 0 invalid.
- Recovered DAGs reproduce recorded closure/length (81/81); rebuilt fixtures reproduce R5 closure, physical length
  and program hash (20/20); R3 forks reproduce physical length (7/7). One discrepancy was found and fixed during the run: a fork DAG with a dead definition
  counted 236 vs 235; closure is now restricted to reachable definitions (the row was recomputed).
- Zero intervention: identical programs whenever `squeeze` was exact (tested on random DAGs, and every exact dev30 row).
- Tests (6): repeated operand and last-use overwrite in 2 registers; targets consumed later; topological
  completeness and peak equal to `peak_live` on random DAGs; never longer than `squeeze`; occupancy 47/48/49 slots
  (emit succeeds iff registers >= peak); lower-bound soundness against exhaustive permutations.
- No adapter failures; failures of the heuristic (1 DAG) are counted, not tied.

## CPU (ledger; actual process time, bench lanes 2/3 for builds)

| phase | CPU-s |
|---|---|
| dev30 recovery + allocation (74+7 DAGs) | 0.5 |
| K=96 anchor builds for cond96 (8) | 82.5 |
| dev30 rebuild confirmation (15 cases, 13 builds) | 199.3 |
| fixture rebuilds + allocation (20, includes one recomputed) | 221.4 |
| R3 extra forks (7) | 92.8 |
| counterexample rebuild and deep search | 15.7 |
| **total ledger** | **612.3 of 1,800** (plus ~5 s of development/tests on cores 0-1) |

The allocator itself costs 0.01 to 0.13 CPU-s per non-exact DAG (0.28 s for all 15 on dev30) against 4.6 to 30.8 s
per 96-wide rebuild (mean 10.3 s anchor; 14.5 s mean recorded for U7 K=96, total 184 CPU-s for dev30). The comparison
is therefore at much less than matched cost, so no LNS budget re-balancing is needed.

## Limits, negative results and what can be concluded

- The gain is conditional on non-exact allocation: 8/37 anchor and 7/37 U7 dev30 programs, 1 of 24 practice U7 programs (0135) and 2 of 15 screened practice anchors (stress 0002/0003). On exact DAGs nothing changes. dev30 is exposed data, so this is diagnostic; confirmation on fresh IDs is
  C's/the coordinator's decision. LNS interaction is untested (C owns it); savings measured here are pre-LNS lengths.
- On the 37 DAGs that fit, the first deterministic order tried (`list-pos`, early stop) fit every time, so DFS and
  randomised restarts are untested contributions; the one DAG where they were needed they did not help. The extra
  machinery is cheap but currently unevidenced.
- A cond96 retry can still win on arithmetic (0968, +2): "new allocator then cond96 if non-exact" is the right
  composition and is a no-op unless the new allocator misses.
- Not concluded: whether any order fits the counterexample; whether the scheduler matters for K=192+ (not tested);
  effect on the final submission score.

## Recommended next steps (not run)

1. Integrate `schedule_squeeze` in place of `squeeze` in the C comparison (with LNS), so cond96 and the new allocator
   are compared downstream at matched total CPU.
2. Propose, not implemented: a bounded exact topological search (branch and bound on the live-set state, memoised on
   the set of executed values, node cap) for DAGs where the heuristic peak is within 1 to 2 of the limit, such as the
   0003 d27 alt1 counterexample; it would separate "unknown" from "certified no-rebuild miss". Rematerialisation only
   if that certificate shows repeated true misses.
3. Fresh-ID confirmation of the non-exact incidence rate before any default change.
