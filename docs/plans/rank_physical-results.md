# R5 rank_physical: physical allocation cost of construction decisions (pilot)

Branch `rank/r5-physical`. Pre-registration committed in ddb0bb9, before any pilot outcome was computed. The results
are below it. Manifest `5748e84942a8603d`, solver 27d340a, seed 0, 4 vCPU x86_64, Python 3.13, one thread.

**Gate: STOP for R5 as a teacher on the 24-puzzle pilot. The comparison basis is the anchor action at the same
snapshot (forks) and the anchor program under the same retry control (whole programs).**
- No predeclared rule changes a physical outcome on any pilot puzzle: VR on 0 puzzles, U7 on 0, PR on 0. P46 is
  costlier than cond96 and gives no gain. The gate needs 5 or more puzzles.
- The forks cover **12 of 24** pilot puzzles (43 of 96 states), so the fork part of the gate is judged on those 12.
  The budget ran out; see "Deviation from the pre-registered spend order".
- The only gain is the hindsight minimum, an upper estimate. It is all arithmetic (completed closure), with no
  allocation gain:
  - mean −1.14 per state over 43 states;
  - best single fork per puzzle, summed: −35 over 12 puzzles (−28 without the largest).
- A cross-fitted linear probe on the pre-decision features loses out of fold: +34 summed over states, W/T/L 4/3/5
  by puzzle.
- Allocation losses do exist on practice data, but only close to the 48-register limit:
  - in 9 of the 130 pilot forks;
  - in U7 on practice_0135 (+65);
  - in 2 stress-selected train_pool puzzles.
  They are a case for a direct allocator (R8 recommendation below), not for a learned ranker.

## Pre-registration (frozen before pilot outcomes)

Development used only `practice_0039` (tiny) and `practice_0004` (train_pool, not a pilot ID).

- **Inputs.** Manifest `5748e84942a8603d`, solver 27d340a, pilot_train (24), snapshots at the manifest's sampled
  decisions on the anchor trajectory (state hashes checked against `exchange/r0_states.jsonl`).
- **Arms (whole programs, fixed DAG).** anchor K=128 (`run_loop(K=128, nalt=1)`), U7-exact K=128 (`nalt=8,
  mode="exact", window=3`, 200k node cap), anchor K=96, U7-exact K=96. Each squeezed by `virtual_registers.squeeze`
  and re-checked with `check_program`. Logged per program: `len(pool.defs)`, required closure, exact-fit flag, the
  realise order that fitted, peak live (an exact mirror of `path_relinking.emit`: `emit` succeeds iff peak <= 48,
  tested), physical length, extra writes (physical - closure) and rebuilds.
- **Retry controls (per arm, all retries charged).** `K128` alone; `cond96`: build 96 only after a non-exact 128
  squeeze, keep the shorter valid; `both`: always build 128 and 96, keep the shorter valid (ties -> 128);
  `P46` (the deterministic pressure rule): build 96 when the 128 squeeze is non-exact **or** its fixed-DAG peak live
  (min over the realise orders) is >= 46; keep the shorter valid.
- **Fork candidates.** At each snapshot: anchor action; U7-exact action (mirror of run_loop's nalt=8 branch, tested
  to reproduce run_loop's next state); near-tied alternatives = `pulse_sbalt.alternatives` slots 1 and 2 (slack=2,
  its own order). Deduplicated by canonical recipe (`rank_manifest.action_defs`), not by value set. The anchor
  action's outcome is the full anchor program (zero-intervention fork, tested by R0). Every other candidate is
  completed with the **anchor continuation** (`nalt=1`, K=128), squeezed and checked.
- **"Virtual cost".** Two notions, both logged: local new writes of the action, and the completed closure size.
- **Fork-level rules judged on physical outcomes (paired vs the anchor action).**
  - `VR`: fewest local new writes; ties -> order (anchor, u7, alt1, alt2).
  - `U7`: the U7-exact action.
  - `PR` (pressure rule): anchor, unless the anchor's prefix peak after the action (`emit` mirror over the pool's
    existing definitions plus the action, pos order) is >= 44; then the candidate minimising (prefix peak after,
    new writes, order).
  - Hindsight minimum over the candidates: upper estimate only, never a gate input.
- **Decomposition.** Δphysical = Δclosure (DAG change caused by the fork) + Δ(physical - closure) (allocation).
- **Features (pre-decision only).** new_writes, new_helpers, targets_hit, added_deps, old_defs_reused, max_fanout,
  critical_depth, max_operand_age, live_now, prefix_peak, prefix_peak_after, pressure_gap (48 - prefix_peak_after),
  rem_after, defs_before. Closure, exact-fit, physical, extra writes, rebuilds and peak are in `labels` only.
- **Spend order and truncation.** Families interleaved (independent, mixed, multiplicative, shared; manifest order
  within a family). (1) fixed-DAG arms for all 24, (2) the stress screen below (240 CPU-s), (3) forks until the
  ledger reaches ~1650 CPU-s, (4) U7-exact K=96 with what remains (dropped first; the `both` control on the U7 arm is
  then reported as missing coverage). Hard stop at 1800 CPU-s summed over the bench lanes.
- **Stress screen (coordinator decision).** `train_pool` minus pilot_train and pilot_val, ordered by (max target bit
  length descending, sha256('rank-r5-stress:'+id)); anchor K=128 squeeze until 240 CPU-s are spent. Non-exact IDs
  form the "stress-selected (train_pool)" subset, reported separately; the 24-puzzle pilot is the primary denominator.
- **Gate (plan, frozen).** Teacher to R6: >= 5 distinct training puzzles with an actionable change and paired
  completed-program savings still positive after dropping the largest winning puzzle, for a deployable or
  predeclared rule (VR, U7, PR, P46) judged on physical outcomes. Wins are counted per puzzle (forks of one puzzle
  are aggregated by summing paired deltas over its states).

## Reproduce

```bash
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
L="flock -n -E 75 /home/user/wt2/bench2.lock taskset -c 2"      # or bench3 / core 3 when busy
taskset -c 0-1 python3 -m pytest -q tests/test_rank_physical.py  # 9 tests
python3 scripts/rank_physical.py smoke
$L python3 scripts/rank_physical.py fixed                        # step 1, 24 pilot puzzles (interleaved order)
$L python3 scripts/rank_physical.py stress                       # frozen stress screen, 240 CPU-s
$L python3 scripts/rank_physical.py forks --cap 1450             # steps 2-3 (chunks of 4 ids were used)
RP_OUT=submissions/rank_physical_stress $L python3 scripts/rank_physical.py fixed --cap 1620 --ids practice_0002,practice_0003
RP_OUT=submissions/rank_physical_stress $L python3 scripts/rank_physical.py forks --stress --cap 1720 --ids practice_0002,practice_0003
$L python3 scripts/rank_physical.py u96 --cap 1790
python3 scripts/rank_physical.py report --out-json docs/plans/rank_physical-data/summary.json --publish
RP_OUT=submissions/rank_physical_stress python3 scripts/rank_physical.py report   # stress subset tables
# equivalently, the whole manifest-driven pilot in the order actually used: $L python3 scripts/rank_physical.py pilot
```

## Outputs

**Exchange files**

| File | Contents | sha256 |
|---|---|---|
| `/home/user/wt2/exchange/rank_physical_rows_v1.jsonl` | 130 rows: 43 states, 12 pilot_train puzzles, all `observed` | b615c0cc29a9655c2a4cbd6e0663484108a294c5560bfc68d0748f681c728410 |
| `/home/user/wt2/exchange/rank_physical_stress_rows_v1.jsonl` | 24 rows: 8 states, 2 stress-selected train_pool puzzles | f735260d8e3aa523d4e99f91d41a13156a90927f8bab60728777d6ffd7fb2bee |
| `/home/user/wt2/exchange/rank_physical_features_v1.json` | Feature names | e12b12a1c6bfaa97791392db989fbc513bf12eba727f397ef1e35bf42a06ea75 |

Rows use `task="physical"`, `units="physical_len"`, `scope="rollout"`, `continuation="anchor"` (nalt=1, K=128),
`teacher="R5"`, `lb=null` and `ub=physical`.

**Features.** 14 pre-decision features, in the order of `rank_physical.FEATURE_NAMES`:
- `new_writes`, `new_helpers`, `targets_hit`;
- `added_deps`, `old_defs_reused`, `max_fanout`;
- `critical_depth`, `max_operand_age`, `live_now`;
- `prefix_peak`, `prefix_peak_after`, `pressure_gap`;
- `rem_after`, `defs_before`.

**Base.** The slot index: anchor = 0, then u7, alt1, alt2 after deduplication. argmin(base) is the anchor
(control).

**Labels** (label data only, never features): closure, exact_fit, physical, extra writes, rebuilds, peak live,
virtual and defs.

**Online interface.** `rank_physical.candidates(dec) -> (actions, phi, base)`. Two tests cover it:
- following argmin(base) reproduces the anchor program definition for definition;
- `RowsReplay` replays practice_0094 and checks, at every committed state hash, that `candidates(dec)` gives
  exactly the committed rows' features, base and action hashes.

**Local data.** Under `docs/plans/rank_physical-data/`:
- `fixed.jsonl`, `forks.jsonl`, `u96.jsonl`, `stress.jsonl` and `ledger.jsonl`;
- `rows.jsonl`;
- `stress/`;
- `summary*.json`;
- the full generated tables, `report_pilot.md` and `report_stress.md`.

## Correctness

- **Snapshots.** All 24 pilot snapshot sets reproduce the `r0_states.jsonl` hashes.
- **Programs.** Every program was squeezed by the real `virtual_registers.squeeze` and re-checked with
  `check_program`. There were 0 invalid outcomes.
- **Peak live.** The peak-live mirror equals `emit` success on 3,000 random DAG/register cases (300 DAGs × registers 2–11).
- **U7 mirror.** The mirrored U7 action reproduces `run_loop(nalt=8)`'s next state. The recipes are distinct after
  deduplication.
- **R1 cross-check.** I diffed against R1's independently run `exchange/rank_baseline_controls_v1.jsonl` (train
  rows):
  - Physical lengths: 137 comparable (arm, rule, puzzle) cells, 0 mismatches. They cover anchor and U7-exact under
    k128, cond96 and both. The 7 cells I lack are U7 `both` on puzzles where I have no U7-96.
  - K=128 program sha256: 48 of 48 equal.
- **R3 cross-check.** I joined R3's `rank_plans_rows_v1.jsonl` physical_len rollout rows (anchor nalt=1
  continuation) with mine on (puzzle, state, action).
  - 129 rows join, and all 129 physical lengths are equal.
  - R3 has 16 forks with physical ≠ virtual. 9 are exactly my 9 non-exact forks. The other 7 are on states or actions
    I did not fork: on 0058, 0060 and 0135, plus extra actions.
  - Those 7 are extra fixed-DAG allocation cases for the R8 test set.
- **Known R0 quirk.** R0's top-level `exact_fit` field is null because it reads the wrong key. Use
  `info.exact_fit`. Also, `len(pool.defs)` can exceed the closure: U7 has one dead definition on practice_0091.
  All "virtual" numbers below are therefore the required closure.

## Step 1: fixed completed DAG (all 24 pilot_train puzzles)

| Arm | sum closure | sum physical | extra writes | non-exact | peak live (min/median/max) | CPU s |
|---|---|---|---|---|---|---|
| anchor K=128 | 4,271 | 4,271 | 0 | 0/24 | 10/43/47 | 223.1 |
| U7-exact K=128 | 4,283 | 4,353 | 70 | 1/24 (practice_0135) | 14/43/50 | 271.0 |
| anchor K=96 | 4,368 | 4,368 | 0 | 0/24 | 10/36/42 | 142.2 |
| U7-exact K=96 | 17 of 24 run (budget) | | 0 | 0/17 | | 121.1 (includes 0135) |

**Finding (with R0).** The anchor fits exactly on every training puzzle, so it has no allocation overhead there.
The 48-register limit is nevertheless close:
- The median anchor peak is 43 live values.
- The maximum is 47, on practice_0012 and practice_0060.
- 9 of 24 anchors peak at 45 or more.

Pool width changes only the DAG:
- **K=96.** It always fits exactly, with a lower peak (median 36). It costs +97 closure (W/T/L 0/3/21 for 96).
- **K=128.** Allocation is not what it loses; its whole difference is arithmetic.

**Allocation case: U7 on practice_0135.** U7 saves 5 closure (308 vs 313). Its peak is 50, so it falls back to
Belady with 70 rebuilds, ending at 378 physical (+65). cond96 rescues it to 320, which is still +7 against the
anchor.

## Retry controls on whole programs (U7-exact vs anchor, paired by puzzle; all retries charged)

| Control | puzzles | anchor sum | U7 sum | Δ | W/T/L | 95% CI (puzzle bootstrap) | CPU anchor / U7 s | 96 builds (anchor/U7) |
|---|---|---|---|---|---|---|---|---|
| K128 | 24 | 4,271 | 4,353 | +82 | 8/8/8 | [−1, 224] | 223 / 271 | 0/0 |
| cond96 | 24 | 4,271 | 4,295 | +24 | 8/8/8 | [−2, 54] | 223 / 282 | 0/1 |
| P46 (pressure retry) | 23 (1 missing U7-96) | 4,024 | 4,049 | +25 | 7/8/8 | [−1, 55] | 242 / 275 | 4/2 |
| both | 17 (7 missing U7-96) | 2,937 | 2,952 | +15 | 5/6/6 | [−2, 35] | 252 / 306 | 17/17 |

**Same comparison on the 17 puzzles that have every arm**

| Control | anchor sum | U7 sum | Δ | W/T/L | 95% CI | CPU anchor / U7 s | 96 builds (anchor/U7) |
|---|---|---|---|---|---|---|---|
| K128 | 2,937 | 3,010 | +73 | 5/6/6 | [−2, 208] | 153 / 185 | 0/0 |
| cond96 | 2,937 | 2,952 | +15 | 5/6/6 | [−2, 35] | 153 / 196 | 0/1 |
| P46 | 2,937 | 2,952 | +15 | 5/6/6 | [−2, 35] | 174 / 205 | 3/2 |
| both | 2,937 | 2,952 | +15 | 5/6/6 | [−2, 35] | 252 / 306 | 17/17 |

On a common denominator, cond96, P46 and both give identical programs. Only their CPU differs: both costs 1.65× the
CPU of cond96.

- **No gain from 96 on an exact anchor.** Neither the pressure rule nor `both` ever improves the anchor: 96 is
  never shorter when 128 fits exactly. Both only add CPU.
- **cond96 explains the whole allocation effect on the pilot.** After it, U7's +24 deficit is arithmetic.
- **The program entering LNS** is the kept shorter valid program. No LNS was run (not needed by R5).

## Steps 2–3: forks from identical snapshots (anchor continuation)

**Coverage**
- 43 of 96 states, on 12 of 24 puzzles.
  - Complete: 0188, 0046, 0023, 0012, 0180, 0094, 0120, 0158, 0052, 0058.
  - Partial: 0127 (2 states), 0048 (1 state).
- Missing (budget): 0111, 0091, 0038, 0135, 0075, 0028, 0007, 0059, 0143, 0106, 0060, 0155. These include 0135,
  the U7 allocation case, and 0060, whose anchor peaks at 47.

**Candidates**
- 130 distinct actions: 3 per state, plus 4 at one state.
- U7-exact deviates from the anchor at only 1 of 43 sampled states. Its action then completes to the same physical
  length as the anchor.

**Outcomes**
- 9 of 130 fork completions do not fit exactly. 7 are on practice_0012, whose anchor peaks at 47; 1 each on 0023
  and 0046.
- There were 0 invalid outcomes.

**Reversals**
- **Completed-closure vs physical**, over 132 same-state pairs: 6 strict reversals and 4 closure ties broken by
  allocation. Example: practice_0012 d10 alt1 has closure −1 against the anchor but physical +28 (29 rebuilds).
- **Local new writes vs physical**, over 57 pairs: the lower local cost loses physically in 15 (26%). In 14 of
  those 57 pairs the local ranking already reverses on the completed closure. Most local-to-physical reversals are
  therefore DAG effects of the continuation, not allocation.

**Rules vs the anchor action** (per-puzzle sums of paired Δphysical; Δclosure is the DAG part, the remainder is
allocation)

| Rule | states changed | puzzles changed | ΣΔphysical | ΣΔclosure | Δallocation | W/T/L | 95% CI | without largest win |
|---|---|---|---|---|---|---|---|---|
| VR (fewest local writes) | 0 | 0 | 0 | 0 | 0 | 0/12/0 | [0, 0] | 0 |
| U7 action | 1 | 0 | 0 | 0 | 0 | 0/12/0 | [0, 0] | 0 |
| PR (pressure ≥ 44) | 0 | 0 | 0 | 0 | 0 | 0/12/0 | [0, 0] | 0 |
| Hindsight min (upper estimate; sum over states) | 17 | 10 | −49 | −49 | 0 | 10/2/0 | [−77, −25] | −36 |
| Cross-fitted linear probe (LOPO, out of fold; sum over states) | 19 | 9 | +34 | | | 4/3/5 | [−23, 120] | +40 |

All ΣΔ columns sum paired deltas over the forked states of each puzzle, up to four per puzzle. They are
state-level opportunity, **not** program savings, and are not comparable with the 4,271 whole-program total. The
program-level view is the best single fork per puzzle:

| Puzzle | Best single fork Δ |
|---|---|
| 0058 | −7 |
| 0046 | −5 |
| 0180 | −5 |
| 0048 | −6 (1 state) |
| 0158 | −4 |
| 0127 | −3 |
| 0052 | −2 |
| 0023 | −1 |
| 0120 | −1 |
| 0188 | −1 |
| 0012 | 0 |
| 0094 | 0 |
| **Sum** | **−35** |

- **VR.** The anchor already has the fewest local writes at all 43 states (ties broken to the anchor).
- **PR.** It is armed (anchor prefix peak ≥ 44) at only 3 of 43 states, and there no candidate has a lower prefix
  peak. The prefix peak treats values that have no user yet as dead, so it *underestimates* future pressure. A
  forward-looking pressure estimate is a candidate refinement, but it is not tested here.
- **Hindsight minimum.** The largest single fork is practice_0058 d3 alt2: closure 240 vs 247 (−7). The −13 for
  0058 in the table is its sum over 4 states.
- **Probe.** Its largest loss is practice_0012, +38 (summed over states): it picks alternatives that then fail
  allocation. Without 0012 the probe is −4. Caveats:
  - The probe was specified *after* fork outcomes were seen. The plan allows it as a feasibility check when only
    hindsight wins.
  - It has no base offset toward the anchor.
  - Feature standardisation used all puzzles.
  So it is weak evidence, but it does not rescue the gate.

## Stress-selected (train_pool), reported separately

**Selection rule** (frozen in the pre-registration)
- Non-pilot train_pool puzzles, ordered by maximum target bits (descending) and then by hash.
- Anchor K=128 screen until 240 CPU-s were spent.
- 15 puzzles were screened. 2 were non-exact: practice_0002 and practice_0003 (anchor peaks 50 and 51).
- 11 of the remaining 13 peak at 46–47.

**Whole programs**

| | anchor K=128 closure / physical | anchor cond96 (K=96) | U7-exact K=128 | best fork (hindsight; DAG changes) | fixed-DAG bound after cond96 (closure − cond96) |
|---|---|---|---|---|---|
| practice_0002 | 235 / 272 (+37 rebuilds) | 249 | 245 (exact) | 236 (d18 alt1, exact): −13 vs cond96 | −14 at most |
| practice_0003 | 257 / 277 (+20) | 268 | 254 (exact) | 253 (d3 alt2, exact): −15 vs cond96 | −11 at most |

**Forks** (8 states, 24 actions)
- 16 of 24 completions are non-exact. That includes every anchor completion: there are 8 anchor rows, all equal
  to the anchor program.
- Closure vs physical: 7 strict reversals and 6 closure ties broken by allocation, over 24 pairs.
- PR changes 1 state (0002 d25: −14, all allocation).
- Hindsight, against the non-retried anchor: the summed table figure (−179) counts the anchor's 37/20 overhead once
  per state, so it is not a program saving. The best single fork per puzzle is −36 (0002) and −24 (0003).

**Limits**
- With 2 puzzles there is no gate evidence. The LOPO probe (−102) is fitted on one puzzle and is not interpretable.
- The plain U7-exact program already beats cond96 on both puzzles, by −4 and −14. On allocation-stressed puzzles,
  avoiding a non-exact squeeze matters more than the arithmetic choice.

## CPU (process time, bench lanes 2/3, one job per core)

Total: **1,783 CPU-s (29.7 CPU-min)** of the 30-minute cap.

**Deviation from the pre-registered spend order.**
- **Planned.** Fixed, then stress screen, then pilot forks up to about 1,650 s, then U7-96 with the remainder
  (U7-96 dropped first).
- **Actual.** The coordinator asked me to follow up the stress-selected puzzles. I stopped pilot forks at 1,450 s and
  spent about 225 s on stress fixed and forks, then 110 s on U7-96. The pilot was also run on 0135 for cond96.
- **Effect.** 12 pilot puzzles have no forks, including 0135 (the U7 allocation case) and 0060 (anchor peak 47). The
  fork-based gate is therefore judged on 12 of 24 puzzles.

| Item | CPU-s |
|---|---|
| Fixed DAG, pilot | 636 |
| U7-96 | 121 |
| Forks, pilot | 551 (candidate generation and features 7.5; completions 543) |
| Stress screen | 250 |
| Stress fixed | 105 |
| Stress forks | 120 |

**Costs**
- **Offline labelling.** Almost all of it is the fork completions, about 4.2 s per fork.
- **Online decision cost.** `candidates(dec)`, which runs alternative generation, U7 selection and features, costs
  about 0.17 s per decision, roughly 5 s per puzzle at ~30 decisions.

**Missing coverage at the cap**
- Forks on 12 pilot puzzles, plus 2 states of 0127 and 3 of 0048.
- U7-96 on 7 pilot puzzles, so `both` is short and P46 misses 1 puzzle.
- No U7-96 on the stress puzzles.

## Negative results and what we can / cannot conclude

**Conclusions on the pilot**
- On the practice training pilot, allocation is not a systematic source of loss for the anchor or for any
  deployable rule: 0 of 24 anchors are non-exact.
- The pilot gain available from choosing among near-tied alternatives is arithmetic:
  - the hindsight minimum is −49, about 1.1% of the 4,271 total, on 10 puzzles;
  - no cheap rule captures it, and a cross-fitted probe makes it worse.
  - This belongs to R3/R4 (plan/group choice), not to a physical-cost model.
- Lower virtual cost does lose physically near the limit. It happened in 9/130 pilot forks, mostly on one puzzle
  (0012), and on 0135 under U7. cond96 explains the U7 program-level case.

**What we cannot conclude**
- Scored puzzles: U7 found more non-exact squeezes there (scored_0751). We ran nothing on scored data, so this
  pilot cannot measure scored-set allocation frequency.
- Half of the pilot puzzles have no forks.
- Single seed and continuation. Other continuations (for example U7) could change the reversal counts.

**Counterexamples**
- practice_0012 d10 alt1: closure −1, physical +28.
- practice_0135 U7: closure −5, physical +65.
- practice_0002 d3 alt1: closure +9, physical −17. Here a *larger* DAG fits better.

## R8 recommendation (not run)

Systematic avoidable allocation losses appear only on the stress-selected puzzles, after the retry:
- anchor non-exact by +37 and +20;
- cond96 still leaves −13 and −15 on the table against exact-fitting forks.

The pilot shows that many programs sit at 45–47 live values. A direct register-allocation optimiser for a
*fixed* completed DAG is the cheapest next lever:
- a pressure-aware topological order (for example Sethi–Ullman-style or min-peak list scheduling);
- exact-fit search over orders before falling back to Belady;
- rematerialisation choices for a few long-lived values.

Upper bounds on what it could save, not demonstrated:
- **Ceilings.** If a fitting order exists, the ceilings are 70 writes (0135 U7) and 37/20 (0002/0003 anchors). Against
  cond96 that is at most 14 and 11 on 0002/0003 (closure vs cond96).
- **Existence not shown.** The peak used here is the minimum over only the three realise orders; 0135 U7 peaks at 50
  in all three. Whether any topological order fits in 48 is open, so the ceilings may not be reachable.
- **Width retry.** On the pilot, avoiding the width-96 retry would also avoid its +97 closure cost; that cost is never
  paid today, because cond96 never fires on an exact anchor.

Evaluate it on fixed DAGs first (closure unchanged, so every saving is allocation), using the non-exact programs
collected here as the test set:
- 0135 U7;
- 0002 and 0003 anchors;
- the 9 + 16 non-exact fork programs;
- R3's 7 additional non-exact forks.
