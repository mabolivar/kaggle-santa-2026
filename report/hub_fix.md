# Lever 2 (hub dissolution), cheap variant: measurement

Lever 2 is in `gap_analysis.md`. Code is in `src/santa/hub_fix.py`. The base is `submissions/v16.csv` (160,885). Every
number here comes from our own programs, the Planner and `mitm_fast`; no public solution file was used.

## Flagging (own data only)

- `pre` is the number of v16 instructions before the first target.
- `cmin` is the cheapest Planner tree cost (budget 3000) from the starts alone, taken over all targets. It is an upper
  bound on the cost to reach a first target.
- A puzzle is flagged when `pre − cmin ≥ 35`. This flags 147 puzzles. They hold 11,925 prefix instructions against
  3,107 for `cmin`, out of 33,685 instructions in total.
- Other thresholds: `pre − cmin ≥ 20` flags 378 puzzles, `≥ 30` flags 203, `≥ 50` flags 60.

## 1. A chain from the starts alone: exact mitm cannot reach any target

- `FastMitmOracle(starts, levels=3)` has tiny level sets. F0..F3 sizes are 1/3/13/57 on scored_0982 (start {1400})
  and 4/27/257/2813 on scored_0001.
- `plan(t)` returns nothing for every target of every probed puzzle. The targets are 41–60 bits and need chains of 12–50
  steps, far beyond 3 levels plus 2 residual levels.
- The Planner (mixed radix) does find chains. Examples: 47 for scored_0982 (prefix 243), 20 for scored_0553 (prefix
  101), 43 for scored_0075 (prefix 230). These are the chains used below.

## 2. The splice alone has a non-positive ceiling in all 1000 puzzles

- Splicing a new chain to target t into v16 saves at most `private_cone(t) − chain(t)`. `private_cone(t)` counts the
  v16 values whose only downstream target is t, including t itself.
- Over all targets and all 1000 puzzles, the best value of this is ≤ 0 in every puzzle. The mean is −12; it is −19 on
  the flagged puzzles.
- Private cones are tiny: 2.8 values on average for the best target of a flagged puzzle, against a 21.8-step chain.
- Nearly the whole prefix is shared: on scored_0982, 229 of the 243 prefix values feed ≥ 2 targets.
- So splicing the chain and dropping the helpers it frees cannot shorten any program before LNS. Any gain has to come
  from rebuilding the rest without the hub.

## 3. Prefix chain + rebuild the rest + 60 s value_lns, against a 60 s control

`hub_fix.construct` is a greedy, cheapest-target-first constructor on a register machine (LRU, as in the other
constructors).

- At every step, each remaining target is priced two ways: the Planner tree cost from the values in registers, and the
  number of missing values in its v16 cone ("keep v16 values where useful").
- The first step is the short chain to the cheapest target.
- Three lineages are built, with planner bias 0, +2 and +5 (a bias > 0 favours v16 cones). They take about 2 s in
  total.

`hub_fix.fix` runs `value_lns.improve` on the shortest lineage alone, for the rest of 60 s. The control is
`value_lns.improve(v16)` for 60 s with the same seed. Both arms run in one process, after `warmup`.

Subset: 20 flagged puzzles, taken as every 7th puzzle in order of `pre − cmin`.

| puzzle | v16 | pre | constructed | treatment 60 s | Δ vs v16 | control 60 s | Δ vs v16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| scored_0982 | 363 | 243 | 558 | 469 | +106 | 363 | +0 |
| scored_0166 | 253 | 179 | 389 | 319 | +66 | 252 | -1 |
| scored_0932 | 296 | 117 | 478 | 393 | +97 | 295 | -1 |
| scored_0687 | 286 | 108 | 442 | 360 | +74 | 284 | -2 |
| scored_0094 | 342 | 107 | 494 | 414 | +72 | 341 | -1 |
| scored_0251 | 264 | 86 | 382 | 321 | +57 | 261 | -3 |
| scored_0207 | 278 | 83 | 407 | 337 | +59 | 277 | -1 |
| scored_0572 | 263 | 73 | 433 | 352 | +89 | 263 | +0 |
| scored_0334 | 287 | 68 | 448 | 372 | +85 | 286 | -1 |
| scored_0977 | 190 | 65 | 263 | 223 | +33 | 189 | -1 |
| scored_0896 | 201 | 63 | 329 | 277 | +76 | 201 | +0 |
| scored_0865 | 286 | 84 | 425 | 342 | +56 | 286 | +0 |
| scored_0805 | 167 | 63 | 256 | 214 | +47 | 164 | -3 |
| scored_0070 | 155 | 59 | 243 | 194 | +39 | 155 | +0 |
| scored_0028 | 162 | 55 | 246 | 195 | +33 | 162 | +0 |
| scored_0988 | 153 | 60 | 258 | 195 | +42 | 153 | +0 |
| scored_0224 | 201 | 62 | 288 | 232 | +31 | 201 | +0 |
| scored_0042 | 191 | 56 | 250 | 217 | +26 | 191 | +0 |
| scored_0247 | 145 | 49 | 193 | 159 | +14 | 144 | -1 |
| scored_0321 | 369 | 70 | 589 | 485 | +116 | 368 | -1 |
| **total** | **4852** | | **7371** | **6070** | **+1218** | **4836** | **−16** |

The treatment is worse than v16 on all 20 puzzles, by 25% on the total, and it never wins. The control gains 16.

Raw rows are in `report/hub_fix_subset.jsonl`.

## Why the cheap variant fails

- **The hub is v16's best structure, not over-building.** On scored_0982, v16 spends 243 instructions on a shared
  basis, then about 4 per target. Without the basis, the greedy pays about 15 per target from registers.
- **The greedy never adopts the hub.** A v16 cone costs about 100 missing values at first, so the myopic greedy never
  pays for the hub again. All three biases give the same 558 on scored_0982.
- **LNS grew the prefixes.** For scored_0166, the prefix and length by lineage are:

  | lineage | prefix | length |
  |---|---:|---:|
  | mitm_fast | 43 | 324 |
  | v10 | 101 | 298 |
  | v13 | 168 | 256 |
  | v16 | 179 | 253 |

  scored_0932, 0687 and 0094 show the same trend. Each LNS gain moved work into shared helpers, so a large prefix is
  how our lineages got short.
- **The gap is in what the hub is made of.** The excess against public in these puzzles is in the shape of the targets'
  final recipes (lever 1), not in having a hub. A short prefix alone gives up the amortisation and does not buy the
  better shapes.

## Decision

- (a) does not help, so per the plan (b), the hub-dissolution move in `value_lns`, was not built.
- The ceiling in §2 also predicts that (b) would rarely be accepted. Dissolving a hub with ≥ 3 consumers forces every
  consumer outside the cap to be re-derived with ≤ 3 new values each, within a budget of |R| − 1.
- Lever 2's estimate of 2–4k in `gap_analysis.md` should be withdrawn. The prefix excess belongs to lever 1.
