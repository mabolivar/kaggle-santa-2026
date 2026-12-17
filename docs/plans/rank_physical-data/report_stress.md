## Step 1: fixed completed DAG (pilot_train)

Puzzles: 2; snapshot hashes match r0_states: 2/2

| Arm | n | sum len(defs) | sum closure | sum physical | sum extra writes | non-exact | rebuilds | peak live min/median/max | CPU s |
|---|---|---|---|---|---|---|---|---|---|
| anchor128 | 2 | 492 | 492 | 549 | 57 | 2 | 57 | 50/51/51 | 30.1 |
| u7_128 | 2 | 499 | 499 | 499 | 0 | 0 | 0 | 46/47/47 | 31.1 |
| anchor96 | 2 | 517 | 517 | 517 | 0 | 0 | 0 | 39/39/39 | 15.3 |
| u7_96 | 0 | missing | | | | | | | |

Per puzzle (closure/physical, peak live):

| puzzle | family | anchor128 | u7_128 | anchor96 | u7_96 |
|---|---|---|---|---|---|
| practice_0002 | mixed | 235/272 (50) NX | 245/245 (46) | 249/249 (39) | - |
| practice_0003 | mixed | 257/277 (51) NX | 254/254 (47) | 268/268 (39) | - |

## Retry controls (whole programs; U7-exact vs anchor, paired by puzzle)

| Control | puzzles | anchor sum | U7 sum | U7 - anchor | W/T/L (U7 vs anchor) | 95% CI (sum delta) | anchor CPU | U7 CPU | 96 runs (anchor/U7) |
|---|---|---|---|---|---|---|---|---|---|
| K128 | 2 (missing 0) | 549 | 499 | -50 | 2/0/0 | [-54, -46] | 30.1 | 31.1 | 0/0 |
| cond96 | 2 (missing 0) | 517 | 499 | -18 | 2/0/0 | [-28, -8] | 45.3 | 31.1 | 2/0 |
| P46 | 0 (missing 2) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |
| both | 0 (missing 2) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |
| K128@common | 0 (missing 0) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |
| cond96@common | 0 (missing 0) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |
| P46@common | 0 (missing 0) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |
| both@common | 0 (missing 0) | 0 | 0 | +0 | 0/0/0 | [None, None] | 0.0 | 0.0 | 0/0 |

Width effect alone (anchor128 vs anchor96, both exact squeezes unless marked), per puzzle physical delta 96-128:
sum physical delta -32, sum closure delta +25, W/T/L(96 better) (2, 0, 0), allocation part -57

## Step 2-3: forks from identical snapshots (anchor continuation)

States: 8 on 2 puzzles; distinct actions per state: 24 total, histogram {3: 8}; U7 deviates from anchor at 0 states.

Fork outcomes: 24 actions, non-exact squeezes 16, invalid 0. Completed-closure vs physical over 24 same-state pairs: strict reversals 7, closure-different-but-physical-tie 0, closure ties broken by allocation 6.

Local new-writes ranking: 12 pairs with different local writes; lower local writes loses physically in 8 (67%).

Of those, lower local writes ends with a larger completed closure (DAG reversal, no allocation involved) in 3/12.

Non-exact fork outcomes (fixed anchor continuation; Δ vs the anchor action at the same state):

| puzzle | decision | action | local writes (anchor) | closure Δ | physical Δ | extra writes | rebuilds | peak live |
|---|---|---|---|---|---|---|---|---|
| practice_0002 | 3 | anchor | 7 (7) | +0 | +0 | 37 | 37 | 50 |
| practice_0002 | 3 | alt1 | 7 (7) | +9 | -17 | 11 | 11 | 50 |
| practice_0002 | 10 | anchor | 6 (6) | +0 | +0 | 37 | 37 | 50 |
| practice_0002 | 10 | alt1 | 7 (6) | +6 | -8 | 23 | 23 | 49 |
| practice_0002 | 18 | anchor | 8 (8) | +0 | +0 | 37 | 37 | 50 |
| practice_0002 | 25 | anchor | 8 (8) | +0 | +0 | 37 | 37 | 50 |
| practice_0002 | 25 | alt1 | 9 (8) | +0 | -14 | 23 | 23 | 51 |
| practice_0002 | 25 | alt2 | 9 (8) | +0 | +0 | 37 | 37 | 50 |
| practice_0003 | 3 | anchor | 8 (8) | +0 | +0 | 20 | 20 | 51 |
| practice_0003 | 3 | alt1 | 9 (8) | -1 | -13 | 8 | 8 | 50 |
| practice_0003 | 11 | anchor | 8 (8) | +0 | +0 | 20 | 20 | 51 |
| practice_0003 | 19 | anchor | 9 (9) | +0 | +0 | 20 | 20 | 51 |
| practice_0003 | 19 | alt1 | 9 (9) | +0 | -9 | 11 | 11 | 51 |
| practice_0003 | 27 | anchor | 9 (9) | +0 | +0 | 20 | 20 | 51 |
| practice_0003 | 27 | alt1 | 9 (9) | +0 | +0 | 20 | 20 | 52 |
| practice_0003 | 27 | alt2 | 10 (9) | +0 | +8 | 28 | 28 | 52 |

Cross-fitted linear probe (leave-one-puzzle-out, pre-decision features, pairwise logistic): 6 states changed, sum Δphysical -102 vs anchor action, W/T/L by puzzle 2/0/0, 95% CI (-172, -32), without largest win -16.

### Rules vs the anchor action (paired; physical delta = closure delta + allocation delta; per puzzle sums)

| Rule | states changed | puzzles changed | sum Δphysical | of which Δclosure (DAG) | Δallocation | W/T/L by puzzle | 95% CI | largest win / loss (puzzle) | sum without largest win |
|---|---|---|---|---|---|---|---|---|---|
| VR | 0 | 0 | +0 | +0 | +0 | 0/2/0 | [0, 0] | 0 (practice_0002) / 0 (practice_0002) | +0 |
| U7 | 0 | 0 | +0 | +0 | +0 | 0/2/0 | [0, 0] | 0 (practice_0002) / 0 (practice_0002) | +0 |
| PR | 1 | 1 | -14 | +0 | -14 | 1/1/0 | [-28, 0] | -14 (practice_0002) / 0 (practice_0003) | +0 |
| ORACLE (hindsight; upper estimate) | 7 | 2 | -179 | +6 | -185 | 2/0/0 | [-228, -130] | -114 (practice_0002) / -65 (practice_0003) | -65 |

Hindsight per state: mean Δ -22.38 over 8 states (7 states improvable); best single fork per puzzle: sum -60 over 2 puzzles, {'practice_0002': -36, 'practice_0003': -24}; without the largest: -24.

PR armed (anchor prefix_peak_after >= 44) at 2/8 states.

Anchor prefix peak after action at sampled states: min 13, median 39, max 52 (PR threshold 44).


## CPU ledger (bench lanes, process time)

 | **total 0.0 s (0.0 CPU-min)**
