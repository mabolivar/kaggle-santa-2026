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

Code: `src/santa/hub_fix.py`, `scripts/hub_eval.py` (`flag`, `run`, `merge`).

Planner costs depend slightly on the order of queries, because its budget and caches are shared. scored_0982's
cheapest chain is 45 in the flag pass and 47 in the splice pass. Numbers below are from whichever pass produced them.

## 1. A chain from the starts alone: exact mitm cannot reach any target

- `FastMitmOracle(starts, levels=3)` has tiny level sets. F0..F3 sizes are 1/3/13/57 on scored_0982 (start {1400})
  and 4/27/257/2813 on scored_0001.
- `plan(t)` returns nothing for every target of every probed puzzle. The targets are 41–60 bits and need chains of 12–50
  steps, far beyond 3 levels plus 2 residual levels.
- The Planner (mixed radix) does find chains. Examples: 45–47 for scored_0982 (prefix 243), 20 for scored_0553 (prefix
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

## 3. Two variants of (a) on 20 flagged puzzles, each against a same-time LNS control

Subset: 20 flagged puzzles, taken as every 7th puzzle in order of `pre − cmin`. Every arm gets 60 s in total, chain
search and construction included, with seed 1, after one `value_lns.warmup`.

**construct (`hub_fix.fix`).** This rebuilds the rest without the hub.

- It is a greedy, cheapest-target-first constructor on a register machine (LRU).
- Each remaining target is priced two ways: the Planner tree cost from the values in registers, and the number of
  missing values in its v16 cone.
- The first step is the short chain. Three lineages are built, with planner bias 0, +2 and +5.
- `value_lns` then runs on the shortest lineage alone, because `improve` always starts from the shortest program in its
  pool.

**splice (`hub_fix.fix_splice`).** This is the literal splice from `gap_analysis.md`.

- Pick the target with the best `private_cone − chain`, add its Planner chain from the starts, and override that
  target's def.
- Drop the helpers this frees (`closure`), then reschedule (`realise`).
- `value_lns` runs on the spliced program alone. scored_0932 could not be scheduled within 48 registers, so its splice
  arm is v16.

**ctrl.** `value_lns.improve(v16)` for 60 s. It was run twice: run 1 together with construct, run 2 together with
splice. LNS is time-chunked, so the two runs differ by noise.

| puzzle | v16 | pre | construct 60 s | spliced (pre-LNS) | splice 60 s | ctrl run 1 | ctrl run 2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| scored_0982 | 363 | 243 | 469 (+106) | 403 (+40) | 363 (+0) | 363 (+0) | 362 (-1) |
| scored_0166 | 253 | 179 | 319 (+66) | 275 (+22) | 252 (-1) | 252 (-1) | 253 (+0) |
| scored_0932 | 296 | 117 | 393 (+97) | n/a | 296 (+0) | 295 (-1) | 295 (-1) |
| scored_0687 | 286 | 108 | 360 (+74) | 301 (+15) | 284 (-2) | 284 (-2) | 284 (-2) |
| scored_0094 | 342 | 107 | 414 (+72) | 368 (+26) | 339 (-3) | 341 (-1) | 339 (-3) |
| scored_0251 | 264 | 86 | 321 (+57) | 276 (+12) | 260 (-4) | 261 (-3) | 262 (-2) |
| scored_0207 | 278 | 83 | 337 (+59) | 302 (+24) | 282 (+4) | 277 (-1) | 278 (+0) |
| scored_0572 | 263 | 73 | 352 (+89) | 278 (+15) | 268 (+5) | 263 (+0) | 262 (-1) |
| scored_0334 | 287 | 68 | 372 (+85) | 302 (+15) | 286 (-1) | 286 (-1) | 286 (-1) |
| scored_0977 | 190 | 65 | 223 (+33) | 203 (+13) | 192 (+2) | 189 (-1) | 190 (+0) |
| scored_0896 | 201 | 63 | 277 (+76) | 213 (+12) | 205 (+4) | 201 (+0) | 201 (+0) |
| scored_0865 | 286 | 84 | 342 (+56) | 307 (+21) | 287 (+1) | 286 (+0) | 286 (+0) |
| scored_0805 | 167 | 63 | 214 (+47) | 184 (+17) | 170 (+3) | 164 (-3) | 166 (-1) |
| scored_0070 | 155 | 59 | 194 (+39) | 164 (+9) | 155 (+0) | 155 (+0) | 155 (+0) |
| scored_0028 | 162 | 55 | 195 (+33) | 172 (+10) | 162 (+0) | 162 (+0) | 162 (+0) |
| scored_0988 | 153 | 60 | 195 (+42) | 167 (+14) | 153 (+0) | 153 (+0) | 153 (+0) |
| scored_0224 | 201 | 62 | 232 (+31) | 211 (+10) | 204 (+3) | 201 (+0) | 201 (+0) |
| scored_0042 | 191 | 56 | 217 (+26) | 191 (+0) | 189 (-2) | 191 (+0) | 190 (-1) |
| scored_0247 | 145 | 49 | 159 (+14) | 154 (+9) | 143 (-2) | 144 (-1) | 145 (+0) |
| scored_0321 | 369 | 70 | 485 (+116) | 400 (+31) | 369 (+0) | 368 (-1) | 369 (+0) |
| **total** | **4852** | | **6070 (+1218)** | | **4859 (+7)** | **4836 (-16)** | **4839 (-13)** |

- **construct** is worse than v16 on all 20 puzzles, by 25% on the total, and by at least 14 on every puzzle.
- **splice** starts 0 to +40 above v16, which matches the ceiling in §2. After 60 s of LNS it ends at +7 on the total,
  20 worse than ctrl run 2 (−13).
  - It beats ctrl run 2 on 4 puzzles: 0166 by 1, 0251 by 2, 0042 by 1, 0247 by 2.
  - It loses on 9 puzzles, by up to 6 (0572), and ties on 7.
  - The 4 wins are within the noise between the two control runs, which differ by up to 2 on one puzzle.
- Neither variant beats the control, so the full run on all 147 flagged puzzles was skipped.

Raw rows: `report/hub_fix_subset.jsonl` (construct and ctrl run 1, lengths only) and `report/hub_fix_run2.jsonl` (splice
and ctrl run 2, with programs).

## Why the cheap variant fails

- **LNS grew the prefixes; they are not over-building.** For scored_0166, the prefix and length by lineage are:

  | lineage | prefix | length |
  |---|---:|---:|
  | mitm_fast | 43 | 324 |
  | v10 | 101 | 298 |
  | v13 | 168 | 256 |
  | v16 | 179 | 253 |

  scored_0932, 0687 and 0094 show the same trend. Each LNS gain moved work into shared helpers, so a large prefix is
  how our lineages got short.
- **The hub pays for itself.** On scored_0982, v16 spends 243 instructions on a shared basis, then about 4 per target.
  Without it, the greedy pays about 15 per target from registers.
- **The greedy never adopts the hub.** A v16 cone costs about 100 missing values at first, so the myopic greedy never
  pays for the hub again. All three biases give the same 558 on scored_0982.
- **Moving one target earlier saves nothing.** The splice pays a 14–47 step chain to free 0–7 private values. LNS then
  only recovers to about v16.
- **The gap is in the target recipes.** The excess against public in these puzzles is in the shape of the targets'
  final recipes, which is lever 1. Having a hub is not the problem: a short prefix alone gives up the amortisation and
  does not buy the better shapes.

## Decision and output

- The cheap variant of lever 2 yields 0. Both forms were tested: the greedy rebuild and the literal splice.
- Per the plan, (b), the hub-dissolution move inside `value_lns`, was not built. It remains untested.
- §2 bounds only a one-target splice with a Planner chain. It does not bound a joint cut regrown with b0–b3, so §2
  cannot rule out (b). My expectation is still that (b) would rarely be accepted, but this is untested: dissolving a
  hub with ≥ 3 consumers forces every consumer outside the cap to be re-derived with ≤ 3 new values each, within a
  budget of |R| − 1.
- Lever 2's 2–4k estimate in `gap_analysis.md` should be revised. The cheap variant yields nothing, and the in-LNS move
  is unmeasured. The lineage table above suggests the prefix excess is better attacked through lever 1.

**`submissions/v16_hub.csv`: 160,866**, 19 below v16 (160,885).

- It is the per-puzzle minimum of v16, splice and ctrl run 2. Every program was checked with `check_program`, and the
  total comes from `score_submission`.
- 13 of the 19 come from the extra 60 s of LNS in the control and are not attributable to hubs.
- The other 6 come from splice wins (0251, 0247, 0042, 0166), within noise.
- Run-1 control programs were not saved, so they are not in the file.
