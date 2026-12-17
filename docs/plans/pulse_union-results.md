# U2 results: minimum union selection

Branch `pulse/u2-union` (base a55465e, solver baseline 93a4bc5). Files: `src/santa/pulse_union.py`, `scripts/pulse_union.py`, `tests/test_pulse_union.py`. Opt-in only; no core file touched. Seed 0 (restarts), manifest `/home/user/wt/manifest.json`.

## Reproduce
```
taskset -c 0-2 python3 -m unittest tests.test_pulse_union
taskset -c 0-2 python3 scripts/pulse_union.py gen --n 100                       # own families, sha256 d217ef20...
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_union.py screen --out submissions/pulse_union/screen.jsonl
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_union.py exchange --file /home/user/wt/exchange/u1_families_v1.jsonl --label u1
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_union.py exchange --file /home/user/wt/exchange/u4_cuts_v1.jsonl --label u4
python3 scripts/pulse_union.py report <rows.jsonl> [--by-size]
```
Config: exact node cap 200000, 2 CPU-s cap per instance (never reached; max 181 nodes). Generation of families is outside the timed arms (about 0.4 s/instance, own source only); each arm is timed by process time from options-built to selection (build ~5e-5 s, reported per row as `build_cpu`).

## Data (sha256)
- `submissions/pulse_union/screen.jsonl` (900 own instances) 076b9e10181d8f94230b7cc89dc5d1b8362f27b0708f06339e2aeaa096fca3b9; inputs `instances.jsonl` d217ef2046dbd9ae5bcff69b11f889af1bad736a09f6ad9b19012605c865577a. Committed copies in `docs/plans/pulse_union-data/`.
- `exchange_u1.jsonl` (5041 rows, 3 MB, not committed) 4cb75c48ccebec8112e3b615feeb8f91cba602aed2ee95e25e57f41c47b43ddb from `u1_families_v1.jsonl` sha a6d6fbda9584c7c0089795cd8db9567c9b967143e609706826e2619ce17e4e22 (5041 lines at consumption time).
- `exchange_u4.jsonl` (569 rows) 99afcc0f1425cbfe9e157a0932bd205dcd968b1deca1f19d7f7cf8847d3f6e5b from `u4_cuts_v1.jsonl` sha 5f74fa1d60484febc75dc5aeb6f4fd876b8c72b8d1f5c3ee36bef8850a05bc43.
Both exchange files existed and were consumed. Raw timing columns are tiny (microseconds); CPU totals below are process time on core 3 under the bench lock.

## Method
Per goal in D, options = every listed plan plus incidental prefixes (for each step producing another obligation, the dependency cone of that step, added to all arms). Options with identical value sets are merged (lowest index kept); proper-superset options are dropped (dominance). Exact: DFS branch-and-bound, goal with the largest minimum incremental cost branched first, safe bound = cost + max over unresolved goals of the minimum incremental cost (not the sum), greedy incumbent. A timeout returns the incumbent with status `feasible` and the proven bound (min over stack bounds); only a completed search returns `exhaustive_restricted_optimum`. A goal with no option gives `infeasible_restricted` (proves only a missing restricted solution). Controls on identical options: (a) greedy fixed goal order, (b) best of random-order restarts for the exact arm's CPU, (c) best greedy over all goal orders (<=5 goals; the strongest order control, charged its own CPU). Every winner (and every greedy) is replayed by `replay_union` (repository Recipe order via `replay_recipes`, duplicate writes rejected, all goals produced, writes == claimed cost). Loader validates every fixture plan (keys, sorted unique arrays, S and D disjoint, D within T, operand availability, exact arithmetic, range, duplicate writes, forward references/cycles, last step is goal).

## Correctness validation
Independent reference: `cartesian_reference` (raw plans, plain sets, no prefixes or pruning) and `cartesian_reference_prefixes` (separate prefix-cone routine), via itertools.product. 60 random families x {prefixes on, off}: exact == Cartesian in all, greedy never below exact, all replays pass. Hand cases: share-7 (5 writes), constructed greedy-gap case (exact 4, greedy 5), prefix-only case (plan only for 15; 11 incidental; cost 5, raw list reports missing), missing goal, 12 malformed-input rejections including a cycle/forward reference and a duplicate write, forced node-cap timeout (status feasible, bound <= cost, replays), deterministic tie behaviour. 9 tests pass. No discrepancy.

## Results
Cost = distinct writes in the union (proxy, not a program length). W/T/L = exact better/tied/worse than the control; "gap" = total writes saved over that control. Exact was never worse.

Own families (synthetic, random S, limit 20/30, up to 7 writes per plan, `shortest` and `random` K-lists; all level-capped so complete-family claims do not apply), n=100 per cell, all 900 solved to restricted optimality:

| goals,K | vs fixed greedy W/T/L (gap) | vs restarts | vs all-orders greedy | max nodes |
|---|---|---|---|---|
| 2,4 | 26/74/0 (30) | 22/78/0 | 10/90/0 | 7 |
| 2,8 | 26/74/0 (29) | 19/81/0 | 7/93/0 | 10 |
| 2,16 | 20/80/0 (20) | 15/85/0 | 7/93/0 | 18 |
| 3,4 | 42/58/0 (50) | 15/85/0 | 12/88/0 | 22 |
| 3,8 | 39/61/0 (48) | 15/85/0 | 10/90/0 | 32 |
| 3,16 | 38/62/0 (46) | 12/88/0 | 12/88/0 | 44 |
| 4,4 | 53/47/0 (76) | 24/76/0 | 13/87/0 | 67 |
| 4,8 | 43/57/0 (55) | 17/83/0 | 11/89/0 | 90 |
| 4,16 | 49/51/0 (60) | 17/83/0 | 13/87/0 | 181 |
| all 900 | 336/564/0 (414) | 156/744/0 (170) | 95/805/0 (101) | 181 |

CPU (s, sum of 900): exact 0.082, greedy fixed 0.006, restarts 0.088 (budget = exact CPU), all-orders 0.072. Worst counterexample for fixed greedy: `g4k4-4-random`, exact 8, greedy 11 (restarts 8). Worst for all-orders: gap 2.

U1 families (`label u1`, tiny exhaustive pairs, 5041 instances, 2 goals, all solved to restricted optimality, 0 invalid, all witnesses replayed):

| U1 variant | n | fixed greedy W (gap) | restarts W (gap) | all-orders W (gap) | max nodes |
|---|---|---|---|---|---|
| full (about 31.7 plans/goal) | 1008 | 146 (146) | 101 | 53 | 79 |
| helper | 1008 | 157 (163) | 124 | 54 | 11 |
| helper_div | 2016 | 347 (366) | 292 | 116 | 11 |
| shortest | 1008 | 223 (232) | 152 | 82 | 11 |
| share-7 | 1 | 0 | 0 | 0 | 1 |

Total over U1 file: fixed greedy loses on 873 (907 writes), restarts 667, all-orders 305 (307); worst `tiny-S2-11-14-helper_div4` exact 5 vs 7 (all-orders matches there); worst for all-orders `tiny-S2-15-19-shortest8` exact 5 vs 7. Exact never worse. Hardest instance: 79 nodes.

U4 cuts (`label u4`, 569 cuts from real puzzles, 4 goals each): every goal has exactly one plan, so there is nothing to select. Exact == every greedy, 0 gains, all replay (max 4 nodes). This validates the pipeline on real-sized values (limits near 7e6) but says nothing about selection value.

## Result categories
- Verified solution quality: none. These are union write counts on supplied lists, not verified puzzle programs. No real-instance (dev30) screen was possible: U1 real-sample and U4 repair families with alternatives do not exist yet, and U4 cuts carry one plan per goal. Marginal savings over v18: not measured; no score claim.
- Exact proof capability: the selector certifies the restricted optimum of the supplied list only (1,500+ instances, all complete). Not a global lower bound. Unproven beyond: timeouts untested at scale since nothing timed out (forced-timeout test only).
- Computational efficiency: exact solves cost microseconds to a few ms (max 181 nodes at 4 goals, K=16), comparable to greedy over all goal orders and about 14x fixed greedy in CPU that is itself near zero. Selection time is negligible next to generating alternatives (about 0.4 s per instance for own generation).
- Negative results: (1) greedy never beats exact, as required; but on U4 real cuts there is zero gain because the lists have one plan per goal. (2) Order restarts under matched CPU recover about half of fixed-greedy losses, all-orders about three quarters; remaining losses are genuine joint-selection gaps (about 10 percent of own instances, 6 percent of U1 pairs). (3) Tie-breaking and merged identical value sets mean physical schedule alternatives with the same value set are not distinguished.
- Caveats: own instances are level-capped enumerations, many with only 2 to 4 goals; K is a retained-list size on tiny limit-20/30 arithmetic; gains may not survive physical scheduling or real value ranges. The incidental-prefix rule was applied to all arms, so it is not credited to exact.

## Recommendation
Keep as a cheap, opt-in selection stage (exact in under a few ms for 2 to 4 goals at K<=16). The stop condition (greedy already captures all savings at matched CPU) is not met on lists with real alternatives: all-orders greedy at matching CPU still loses on 6 to 10 percent of cases. But the value is unproven for scoring: next step is for the coordinator to run it on U1 real-sample families and U4 cuts that actually carry alternatives (shortest-first versus capped family, greedy versus exact, same total CPU including generation, replayed in the 48-slot model). Defer column generation and any global-bound interpretation.
