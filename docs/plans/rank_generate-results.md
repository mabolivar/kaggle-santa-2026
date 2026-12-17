# G results: alternative arithmetic generators (`rank_generate`, issue #7)

Manifest hash `a7aa78d8eb7b4b19`. Base solver `2c0e60a` (coordinator commit `6bb6cb3`). Branch `pilot/g-generate`. No LLM calls, no ranker, nothing run on dev30 or the reserved set. Train = 24 practice puzzles (design), validation = 12 practice puzzles (run once, after the protocol commit `3a3a589`, no tuning on it).

## Decision: DEFER both families
- **`chain`** passes the novelty half of the gate and fails the value half. It commits a family recipe that differs from the base action on **6 distinct TRAIN puzzles** (9 puzzles change the committed action at some state), but verified savings are **negative on both splits**: train physical **+3** (W/T/L 4/16/4, +9 after dropping the largest win), validation physical **+7** (1/9/2, +9 after dropping the largest win) at equal cost. Savings do not survive dropping the largest win; there is no saving to drop on validation.
- **`qr`** (shared quotient helper bundles; scope limited to this pairing, see coverage) changes the committed action at **0 states** on 24 train puzzles, so it fails novelty. No full construction differs from control. It was not run on validation (arms), by protocol.
- Local (window-cost) savings are real but small and do not convert: strict window-cost gains at 9 of 710 train states (16 values total) and 3 of 361 val states (5 values), 11 of the 12 changed puzzles (train+val) had a first-change local gain, but only 5 of 12 ended with a shorter physical program (6 ended longer, 1 tied).

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 -m pytest tests/test_rank_generate.py                       # 4 tests, <1 s
python3 scripts/rank_generate.py check --puzzle practice_0007       # zero intervention + resume == full run
# timed (bench lane, chunked, resumable; one puzzle at a time = one hooked pass + changed-family continuations):
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/rank_generate.py run --split train --cpu-chunk 700
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/rank_generate.py run --split val --arms chain --cpu-chunk 500
python3 scripts/rank_generate_report.py train ; python3 scripts/rank_generate_report.py val
taskset -c 0-1 python3 scripts/rank_generate.py trace --puzzle practice_0012,practice_0060 --out docs/plans/rank_generate-data/trace_x.json
```
Files: `src/santa/rank_generate.py`, `scripts/rank_generate.py`, `scripts/rank_generate_report.py`, `tests/test_rank_generate.py`, `docs/plans/rank_generate-data/` (all < 1 MB). sha256: rows_train `3f134b31d70742c384ae35c3229325507c75ce98ddb7862b5bf2f98e6360a0ca`, rows_val `1f56f8637c63adc3fe5c852336694784b390845771bdcd487209a203adcacd1a`, summary_train `198a9932641b97d636e96b27014bda98a8054de470d764dbb442dc96cd32ddc2`, summary_val `a85fe384a81105981092c96e532d456133d0c1b5a0713d8101cdb410b92220a2`, trace files `80bf0799...`, `09d4c0bf...`. Seeds are not applicable (all code is deterministic); peak live count and rebuilds were NOT computed (physical length = `squeeze` + `check_program`, virtual = definitions). Rows carry puzzle, split, per-decision state hash, price, base/n11/chain/qr/both action hash, window cost, slot, family flag and tag, node count and status, M12 bundle sets, lengths (virtual, physical, exact_fit, verified), program hash, phase CPU.

## What was built
Two deterministic families appended AFTER the base list (`pulse_sbalt.alternatives`, nalt=8, slot 0 = the split-beam anchor, untouched); up to 3 extras per family per goal; `patched()` swaps `rank_manifest.alternatives` so the SAME `run_loop` / `continue_from`, pool, exact `select_window` (window 3, node cap 200k; max 82 nodes observed, 0 non-exhaustive) and continuation are used by control and arms.
- **chain**: goal t derived from another remaining target u, built first with the plan `run_loop` would use for u: `t = u +- d`, `t = u*q +- r` (q = t//u or +1), `t = u/y`; d, q, r reachable from the frozen pool with at most two writes. Extras limited to a marginal cost (beyond u's plan) no larger than the shortest base plan.
- **qr**: M12's shared-helper bundle proposal rule (cheap x, h in {t//x, t//x+1}, small residual, >= 2 targets) offered as ordinary alternatives for each bundle goal (plan(h); y*h; g = y*h +- s), decided by the exact union instead of M12's quick-estimate margin.
- Recipes are self-contained (operands are starts, frozen-pool defs or earlier steps of the same plan), positive, <= value limit, exact division, no value taken from another plan (so no cycles) (checked by replaying through `pulse_union.load_fixture`). Extras are deduplicated by new-value set for the local objective; distinct recipes of an identical value set are counted as witness variants (0 occurred in the real runs, tested synthetically).

## Coverage vs M12 (`shared_helpers.propose`, same states)
M12's `propose` was called at every one of 1071 states. Over 24+12 puzzles: my bundle rule produced 138 helper proposals (109 train, 29 val), M12 103 (75 + 28) and **all of M12's are contained in mine** (28 of 29 on val, 75 of 109 on train); the extra 34+1 are the helpers M12 gates out through its shortlist filter and quick-saving filter. Specific new coverage: (a) `chain` relations between two TARGETS (M12 only builds non-target helpers; in the control programs only 7 of 712 train targets use another target as an operand, so these relations are essentially absent from current output); (b) shared helpers embedded in a goal's plan and decided by the exact window union (M12 builds h as a separate round). Bundles exist at 58 of 710 train states, almost all in the multiplicative family (55); `shared` family 2, `independent` 1, `mixed` 0. Missing motifs: random "independent" puzzles have no cheap differences or quotients between targets (best chain relation costs about as much as the plan it replaces); `qr` plans are rarely competitive in the exact union (selected 0 of 9 states with qr extras).

## Novelty and value (counts at 710 train / 361 val states of the control trajectory; identical state, identical continuation)
| | train chain | train qr | val chain |
|---|---|---|---|
| states with extras in t's list | 35 | 9 | 17 |
| state action changed | 10 | 0 | 3 |
| family recipe committed (differs from base) | 6 | 0 | 2 |
| changed via a peer goal's list (base plan kept) | 3 (+1 tie flip) | 0 | 1 |
| strict window-cost gain / total local saving (values) | 9 / 16 | 0 | 3 / 5 |
| unique committed actions that differ from base | 10 | 0 | 3 |
| selection frequency given extras | 17.1% | 0% | 11.8% |
| puzzles with a changed action / with family commit | 9 / 6 | 0 / 0 | 3 / 2 |
| list-size control (nalt=11, no family): actions changed | 0 | | 0 |
Tags committed: diff 3 (train) + 2 (val), mulr 2, div 1. Train chain changes by puzzle family: multiplicative 4 (3 family commits), mixed 3 (2), shared 3 (1), independent 0.

**Verified results (every program re-checked with `check_program`; 0 unverified programs; generator failures (summed over `gen_stats_pass`, 36 puzzles x all families, arm tails not recorded): 802 chain candidates, 4 failed (u could not be prepared), 110 qr candidates, 0 failed, 0 exception paths; none converted to a tie silently (a failed candidate is simply not offered, counted); control reproduces R1 `exact k128` virtual and physical lengths on all 36 puzzles).** Delta = arm - control (negative = arm shorter); bootstrap resamples puzzles (2000, seed 0).
| arm vs control | n | virtual sum | physical sum | W/T/L (physical) | drop largest win | 95% boot (physical) | largest win | largest loss | CPU arm / control |
|---|---|---|---|---|---|---|---|---|---|
| chain, train | 24 | -14 (6/16/2) | **+3** | 4/16/4 | +9 | [-22, +29] | 0091 -6 | 0060 +6 | 266 / 275 s |
| qr, train | 24 | 0 | 0 | 0/24/0 | 0 | [0, 0] | | | 275 / 275 s |
| chain, validation | 12 | +7 | **+7** | 1/9/2 | +9 | [-4, +23] | 0129 -2 | 0149 +7 | 128 / 129 s |
**Attribution by type of first change** (physical delta vs control): chain recipe committed in the first action (8 puzzles): train 6 puzzles +13 (W/T/L 1/1/4: 0091 -6; 0012 +5, 0060 +6, 0048 +2, 0155 +6; 0007 tie), val 2 puzzles 0 (0129 -2, 0193 +2). Changed only through a peer goal's extended list, base plan committed (4 puzzles; includes the 0120 tie flip, which is a different base plan at equal local cost): train 3 puzzles -10 (0023 -1, 0120 -5, 0143 -4), val 1 puzzle +7 (0149). So the chain RECIPES themselves are net negative on train and neutral on val; the train gain of the blended arm comes from tie-/peer-driven flips, not from committing chain recipes. These are post hoc groupings of 12 puzzles, exploratory.

Hindsight best-of-forks (control, chain, qr; diagnostic only, not deployable): train -16, val -2.
Physical reversals (first-change window-cost gain but worse final physical length): train 4 of 8 puzzles with a first-change local gain; val 2 of 3. Two train reversals are pure allocation: 0012 (virtual -5, physical +5) and 0060 (virtual -1, physical +6) lose 10 and 7 instructions to squeezing the longer arm DAG into 48 slots. Virtual savings (-14 train) are therefore overstated as a deployable gain.

## Where the savings go (first downstream loss), `docs/plans/rank_generate-data/trace_*.json`
Per-decision difference in committed definitions, arm minus control, from the first divergent decision:
- The first action is locally longer than the anchor in the committed cases (e.g. 0012: +6 definitions at the change, 0155 +2, 0048 +2, 0193 +2): the plan contains u (or a u/d chain) built early.
- The sharing the window union priced does not materialise one round later. After the change the next windows are rebuilt from the new pool and the peer goals choose their own plans (nalt=8 windows re-optimise from scratch); at the first or second following decision the arm is already further behind: 0155 +2 -> +3 -> +3 -> +4 ... ending +6 (+10 at peak); 0048 +2 -> +3 -> +4 ... ending +2; 0193 +2 ... ending +2; 0149 (peer-list change) briefly -2 then +3..+6, ending +7.
- Recoveries exist (0012 from +6 to -5; 0060 from +9 to -1) but both are cancelled by allocation. The signal is a chaotic continuation: the local objective prices one window, not the DAG.
- So novelty is not the bottleneck for `chain` (6 puzzles); value is. Final-length outcomes are a sign-balanced draw (4 W / 4 L train, 1 W / 2 L val) with mean slightly negative.

## CPU ledger (budget 1,800 CPU-s)
Total about **940 CPU-s** (an upper-bound reading: dev items marked estimate) (`cpu_ledger.jsonl`): design probes 110, train run (24 puzzles) 478 CPU-s / 480 s wall, validation run (12 puzzles) 208 CPU-s / 209 s wall, zero-intervention check 17, traces 119, tests and smoke 8. Of the pass CPU, the control's own construction plus its base selection is 275 s (train) and 129 s (val); diagnostics evaluated at every state but not part of any arm (nalt=11 control, `both`, M12 `propose`, the unused qr/chain decisions) cost 170 s (train) and 80 s (val). Charged in the arm comparisons: arm CPU = control construction before the change + the arm's own window selection with extended lists + continuation + `program_of`/`check_program` (0.02 s total). CPU caveats: when the hook returns `None` (anchor kept), `run_loop` re-solves the base window itself, so the control column `cpu` (= construction + base selection) double-counts that window by about 40 s train / 19 s val; arm CPU carries the same double count in its prefix plus its own extended selection but not in its tail, so arm CPU in the table is an upper bound and the control figure is `cpu_construct` + base select. The clean paired full runs from the trace files (control vs chain arm, whole puzzle, same process, seconds): 0048 4.0/4.6, 0155 8.6/8.7, 0012 13.0/12.5, 0060 12.6/13.8, 0149 9.8/10.1, 0193 4.7/5.7, i.e. the chain arm costs about +0.4 s per changed puzzle (+4%) at equal pool and continuation. Generation overhead of the family alternatives is tiny (chain 30.6 s of hook CPU over 710 states including exact selection, i.e. 0.04 s per state; tails 0.15 s), so arm and control cost are equal within noise (CPU readings varied about 20% in earlier waves).

## Correctness validation
- Zero intervention: `patched(families=())` equals `construct_alt(nalt=8)` definition for definition (0007); the hooked pass (which commits the base action itself) reproduces R1 `exact k128` virtual and physical lengths on all 36 puzzles (0 mismatches).
- Resume from the first-change snapshot equals a full from-scratch patched run: on 0007 for both families (virtual 92, weak since it equals control) and on six changed puzzles via the trace full runs (virtual 119, 149, 231, 234, 182, 127 = the arm rows for 0048, 0155, 0012, 0060, 0149, 0193).
- Tests (`tests/test_rank_generate.py`): a shared derivation with a locally longer first action wins the exact union (65 = 130/2 with 130 a target reused as an intermediate; local cost 6 -> 4, committed plan contains the target and is not shorter than the anchor); equal value sets with different recipes are deduplicated for the local objective with both recipes preserved in `info["recipes"]` (0 such collisions in the real runs); recipes replay (positive, bounded, exact division, self-contained); family-free output equals the base list and `patched` restores the original function.

## Limitations and cautions
- One forced first action followed by the family-extended continuation, not a hand-picked policy; puzzles with no changed state are ties by determinism (checked on one puzzle, not all).
- Extras are added beyond nalt=8 (frozen base). The nalt=11 control (lists larger than the base list at 855 of 1071 states, so not vacuous), which gives the base generator a list size comparable to base+extras, changes no actions, so the changes come from the new recipes, not from list size.
- qr scoping: `bundles` draws from the eight most expensive targets while the window holds the three cheapest, so a bundle goal is often outside the window; qr extras reached a list at only 10 of 64 states with a bundle (train 58, val 6; remaining targets at those states: median about 15). The negative is for this pairing, not for quotient sharing in general. The attribution of M12's missing 35 helpers to its shortlist and quick-saving gates is inferred (its statistics were not collected).
- Only first-change forks; later changed states on the arm trajectory are not separately forked. Validation n = 12, so all conclusions are exploratory. `qr` was not run on validation.
- Hindsight minima are diagnostic, losses are real: the chain arm is physically longer than control on 6 of 36 puzzles (by 2-7) and shorter on 5 (by 1-6).

## Recommended next steps (not run)
1. Do not wire either family into the default generator. 2. If generation is revisited: evaluate chain relations only on multiplicative/shared/mixed puzzles (0 relations on independent ones) and make the window price survive the next round (price a committed first action with peers' plans pinned to the DAG, i.e. the next window's re-optimisation), since the first downstream loss is one round after the change. 3. Combine with the R8 allocation work only after an independent decision: the chain arm's virtual saving (-14 train) is cancelled by allocation losses of 7-10 instructions on two puzzles. 4. Generator evolution or LLM-written generators should be tried against this exact harness (`rank_generate.patched` plus the hooked pass) on training puzzles only.


## Predeclared protocol (committed in 3a3a589 before any outcome run)

Manifest hash `a7aa78d8eb7b4b19`. Base solver `2c0e60a`. Train = 24 practice puzzles (design), validation = 12 (advance test only).

## Protocol frozen before any outcome run
- Families (at most two, deterministic, appended after the base list; base list = `pulse_sbalt.alternatives` nalt=8, slot 0 = anchor):
  `chain` (goal derived from another remaining target u: u +- d, u*q +- r, u/y; d,q,r reachable from the pool with at most two writes; plan of u = the plan `run_loop` would use for u),
  `qr` (M12-style shared quotient helper bundles offered as exact-selected alternatives). At most 3 extras per family per goal, extras bounded (chain: marginal length <= shortest base plan; qr: length <= shortest + 4).
- Selection: `select_window` exact, window 3, nalt 8 (frozen), node cap 200k. Continuation: `rank_manifest.run_loop` / `continue_from` with `rank_manifest.alternatives` patched to the family generator.
- One hooked U7-exact pass per puzzle commits the base action at every state while evaluating base, base at nalt=11 (list-size control), chain, qr and both on the identical state. A full family construction is only run (from the first state where the family's committed action differs, forced there) for puzzles with a change; unchanged puzzles are ties by determinism (checked on a puzzle).
- Counts per state: family recipe committed / strict local gain / tie flip. Gate: advance a family if it commits a family recipe that differs from the base action on >= 5 distinct TRAIN puzzles AND verified validation savings (physical, per puzzle, vs the control at equal cost) stay positive after dropping the largest winning puzzle.
- CPU charged: hook generation + selection, continuation, `program_of`/`check_program`. Control CPU = hooked-pass construction + base selection.
