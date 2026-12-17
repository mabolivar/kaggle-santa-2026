## Step 1: fixed completed DAG (pilot_train)

Puzzles: 24; snapshot hashes match r0_states: 24/24

| Arm | n | sum len(defs) | sum closure | sum physical | sum extra writes | non-exact | rebuilds | peak live min/median/max | CPU s |
|---|---|---|---|---|---|---|---|---|---|
| anchor128 | 24 | 4271 | 4271 | 4271 | 0 | 0 | 0 | 10/43/47 | 223.1 |
| u7_128 | 24 | 4284 | 4283 | 4353 | 70 | 1 | 70 | 14/43/50 | 271.0 |
| anchor96 | 24 | 4368 | 4368 | 4368 | 0 | 0 | 0 | 10/36/42 | 142.2 |
| u7_96 | 17 | 3011 | 3011 | 3011 | 0 | 0 | 0 | 14/36/42 | 121.1 |

Per puzzle (closure/physical, peak live):

| puzzle | family | anchor128 | u7_128 | anchor96 | u7_96 |
|---|---|---|---|---|---|
| practice_0046 | independent | 254/254 (43) | 254/254 (43) | 265/265 (39) | 264/264 (39) |
| practice_0012 | mixed | 234/234 (47) | 236/236 (47) | 242/242 (38) | 244/244 (38) |
| practice_0094 | multiplicative | 129/129 (39) | 129/129 (39) | 130/130 (35) | 130/130 (35) |
| practice_0158 | shared | 221/221 (45) | 220/220 (41) | 230/230 (38) | 230/230 (38) |
| practice_0058 | independent | 247/247 (45) | 246/246 (46) | 249/249 (37) | - |
| practice_0060 | mixed | 238/238 (47) | 235/235 (45) | 241/241 (42) | - |
| practice_0155 | multiplicative | 143/143 (38) | 143/143 (38) | 148/148 (34) | - |
| practice_0091 | shared | 203/203 (41) | 208/208 (45) | 215/215 (32) | - |
| practice_0135 | independent | 313/313 (46) | 308/378 (50) NX | 319/319 (39) | 320/320 (42) |
| practice_0028 | mixed | 213/213 (45) | 212/212 (44) | 222/222 (37) | - |
| practice_0059 | multiplicative | 135/135 (38) | 135/135 (38) | 135/135 (32) | - |
| practice_0106 | shared | 155/155 (32) | 164/164 (38) | 158/158 (30) | - |
| practice_0188 | independent | 203/203 (45) | 201/201 (45) | 206/206 (37) | 205/205 (37) |
| practice_0023 | mixed | 174/174 (46) | 176/176 (43) | 176/176 (38) | 176/176 (36) |
| practice_0180 | multiplicative | 147/147 (43) | 146/146 (41) | 148/148 (35) | 148/148 (32) |
| practice_0120 | shared | 144/144 (36) | 149/149 (41) | 147/147 (34) | 151/151 (35) |
| practice_0052 | independent | 192/192 (45) | 191/191 (45) | 196/196 (37) | 196/196 (37) |
| practice_0127 | mixed | 181/181 (42) | 181/181 (42) | 183/183 (36) | 182/182 (39) |
| practice_0048 | multiplicative | 117/117 (38) | 117/117 (37) | 119/119 (34) | 118/118 (35) |
| practice_0111 | shared | 167/167 (44) | 167/167 (44) | 172/172 (39) | 174/174 (40) |
| practice_0038 | independent | 36/36 (10) | 37/37 (14) | 36/36 (10) | 37/37 (14) |
| practice_0075 | mixed | 184/184 (43) | 184/184 (44) | 186/186 (36) | 186/186 (36) |
| practice_0007 | multiplicative | 93/93 (32) | 92/92 (31) | 93/93 (32) | 92/92 (31) |
| practice_0143 | shared | 148/148 (36) | 152/152 (34) | 152/152 (30) | 158/158 (32) |

## Retry controls (whole programs; U7-exact vs anchor, paired by puzzle)

| Control | puzzles | anchor sum | U7 sum | U7 - anchor | W/T/L (U7 vs anchor) | 95% CI (sum delta) | anchor CPU | U7 CPU | 96 runs (anchor/U7) |
|---|---|---|---|---|---|---|---|---|---|
| K128 | 24 (missing 0) | 4271 | 4353 | +82 | 8/8/8 | [-1, 224] | 223.1 | 271.0 | 0/0 |
| cond96 | 24 (missing 0) | 4271 | 4295 | +24 | 8/8/8 | [-2, 54] | 223.1 | 282.1 | 0/1 |
| P46 | 23 (missing 1) | 4024 | 4049 | +25 | 7/8/8 | [-1, 55] | 241.7 | 274.5 | 4/2 |
| both | 17 (missing 7) | 2937 | 2952 | +15 | 5/6/6 | [-2, 35] | 252.1 | 306.3 | 17/17 |
| K128@common | 17 (missing 0) | 2937 | 3010 | +73 | 5/6/6 | [-2, 208] | 152.5 | 185.1 | 0/0 |
| cond96@common | 17 (missing 0) | 2937 | 2952 | +15 | 5/6/6 | [-2, 35] | 152.5 | 196.2 | 0/1 |
| P46@common | 17 (missing 0) | 2937 | 2952 | +15 | 5/6/6 | [-2, 35] | 174.1 | 205.0 | 3/2 |
| both@common | 17 (missing 0) | 2937 | 2952 | +15 | 5/6/6 | [-2, 35] | 252.1 | 306.3 | 17/17 |

Width effect alone (anchor128 vs anchor96, both exact squeezes unless marked), per puzzle physical delta 96-128:
sum physical delta +97, sum closure delta +97, W/T/L(96 better) (0, 3, 21), allocation part +0

## Step 2-3: forks from identical snapshots (anchor continuation)

States: 43 on 12 puzzles; distinct actions per state: 130 total, histogram {3: 42, 4: 1}; U7 deviates from anchor at 1 states.

Fork outcomes: 130 actions, non-exact squeezes 9, invalid 0. Completed-closure vs physical over 132 same-state pairs: strict reversals 6, closure-different-but-physical-tie 1, closure ties broken by allocation 4.

Local new-writes ranking: 57 pairs with different local writes; lower local writes loses physically in 15 (26%).

Of those, lower local writes ends with a larger completed closure (DAG reversal, no allocation involved) in 14/57.

Non-exact fork outcomes (fixed anchor continuation; Δ vs the anchor action at the same state):

| puzzle | decision | action | local writes (anchor) | closure Δ | physical Δ | extra writes | rebuilds | peak live |
|---|---|---|---|---|---|---|---|---|
| practice_0046 | 11 | alt2 | 8 (8) | -2 | +0 | 2 | 2 | 49 |
| practice_0023 | 25 | alt2 | 7 (7) | +0 | +15 | 15 | 15 | 50 |
| practice_0012 | 3 | alt1 | 3 (3) | -2 | +10 | 12 | 12 | 49 |
| practice_0012 | 3 | alt2 | 4 (3) | -2 | +3 | 5 | 5 | 49 |
| practice_0012 | 10 | alt1 | 8 (8) | -1 | +28 | 29 | 29 | 49 |
| practice_0012 | 10 | alt2 | 8 (8) | +0 | +20 | 20 | 20 | 51 |
| practice_0012 | 18 | alt1 | 10 (9) | +2 | +10 | 8 | 8 | 51 |
| practice_0012 | 25 | alt1 | 9 (9) | +1 | +17 | 16 | 16 | 50 |
| practice_0012 | 25 | alt2 | 10 (9) | +1 | +14 | 13 | 13 | 50 |

Cross-fitted linear probe (leave-one-puzzle-out, pre-decision features, pairwise logistic): 19 states changed, sum Δphysical +34 vs anchor action, W/T/L by puzzle 4/3/5, 95% CI (-23, 120), without largest win +40.

### Rules vs the anchor action (paired; physical delta = closure delta + allocation delta; per puzzle sums)

| Rule | states changed | puzzles changed | sum Δphysical | of which Δclosure (DAG) | Δallocation | W/T/L by puzzle | 95% CI | largest win / loss (puzzle) | sum without largest win |
|---|---|---|---|---|---|---|---|---|---|
| VR | 0 | 0 | +0 | +0 | +0 | 0/12/0 | [0, 0] | 0 (practice_0012) / 0 (practice_0012) | +0 |
| U7 | 1 | 0 | +0 | +0 | +0 | 0/12/0 | [0, 0] | 0 (practice_0012) / 0 (practice_0012) | +0 |
| PR | 0 | 0 | +0 | +0 | +0 | 0/12/0 | [0, 0] | 0 (practice_0012) / 0 (practice_0012) | +0 |
| ORACLE (hindsight; upper estimate) | 17 | 10 | -49 | -49 | +0 | 10/2/0 | [-77, -25] | -13 (practice_0058) / 0 (practice_0012) | -36 |

Hindsight per state: mean Δ -1.14 over 43 states (17 states improvable); best single fork per puzzle: sum -35 over 12 puzzles, {'practice_0012': 0, 'practice_0023': -1, 'practice_0046': -5, 'practice_0048': -6, 'practice_0052': -2, 'practice_0058': -7, 'practice_0094': 0, 'practice_0120': -1, 'practice_0127': -3, 'practice_0158': -4, 'practice_0180': -5, 'practice_0188': -1}; without the largest: -28.

PR armed (anchor prefix_peak_after >= 44) at 3/43 states.

Anchor prefix peak after action at sampled states: min 8, median 28, max 46 (PR threshold 44).

## Stress screen: stress-selected (train_pool)

Screened 15 non-pilot train_pool puzzles (rule in pre-registration); non-exact: 2; peak live max 51; screen CPU 250.0 s

| puzzle | family | bits | closure | physical | exact | peak live |
|---|---|---|---|---|---|---|
| practice_0019 | shared | 60 | 192 | 192 | True | 36 |
| practice_0055 | independent | 60 | 314 | 314 | True | 47 |
| practice_0054 | independent | 60 | 318 | 318 | True | 47 |
| practice_0035 | mixed | 60 | 237 | 237 | True | 47 |
| practice_0176 | independent | 60 | 289 | 289 | True | 47 |
| practice_0002 | mixed | 60 | 235 | 272 | False | 50 |
| practice_0151 | independent | 60 | 300 | 300 | True | 47 |
| practice_0003 | mixed | 60 | 257 | 277 | False | 51 |
| practice_0018 | independent | 60 | 316 | 316 | True | 47 |
| practice_0122 | independent | 60 | 289 | 289 | True | 47 |
| practice_0179 | independent | 60 | 311 | 311 | True | 46 |
| practice_0102 | independent | 60 | 273 | 273 | True | 46 |
| practice_0154 | independent | 60 | 305 | 305 | True | 47 |
| practice_0087 | mixed | 60 | 221 | 221 | True | 44 |
| practice_0164 | mixed | 60 | 232 | 232 | True | 47 |

## CPU ledger (bench lanes, process time)

fixed: 740.9 s | u96: 121.1 s | stress: 250.0 s | forks: 671.2 s | **total 1783.2 s (29.7 CPU-min)**
