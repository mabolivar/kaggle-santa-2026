# G2 results: new arithmetic construction ideas (`pilot3_generators`, issue #7)

Manifest hash `39b05cb02807b42c`. Base solver `4f6f26a` (`pilot2/integration`), branch `pilot3/g2-generators` from `d1e1732`. Splits: practice train (24, design and novelty gate), practice validation (12, downstream test, only if an idea clears the gate). Nothing on the reserved 100, the 40 incidence IDs or any new ID. No LLM calls, no default changes, no submissions.

## Frozen protocol (committed before any train/validation outcome)

### What was already known when this was frozen (full disclosure)
- The pilot-wave G results (`rank_generate-results.md`) were read in full, including **validation** numbers: `chain` was physically +3 on train (W/T/L 4/16/4, +9 without the largest win) and +7 on validation (1/9/2); `qr` changed nothing on train. The diagnostic traces showed the arm falling behind one round after the change (first action +2 to +6 definitions longer, deficit growing at the next windows). Validation is therefore **not pristine for chain-derived proposals**; any positive validation result here is to be read as exploratory.
- The old rows and traces for train (0012, 0060, 0048, 0155) were used for the diagnosis below. The 0149/0193 traces (validation) were not used for design.
- Dev runs before this freeze, on train puzzles only: `practice_0038` (warm-up, 0.1 s, no change) and `practice_0007` (profiling). On 0007 all control state hashes and base-action hashes equal the pilot-wave rows (so the base move 2c0e60a -> 4f6f26a changed nothing there), control virtual 92. The 0007 profile also showed: idea S commits a different action at 8 of 28 states, final +2 (94 vs 92, one instance); idea A was eligible at 0 of 28 states **with partner cost(d) <= 1**, so the eligibility bound was loosened to cost(d) <= 2 (the bound `chain` already used) before any further run. No other outcome was seen. No parameter was tuned on the 0007 outcome beyond that eligibility bound.

### Diagnosis (training data only, from pilot-wave rows; zero new CPU)
- Chain extras exist in the list of the committed goal at only **35 of 710** train states (base list already has 8 plans at 596 of 710), at prices 3 to 9, and the committed family recipe is longer than the anchor by 2 to 6 definitions (0012 +6, 0155 +2, 0048 +2). The train traces (0012, 0060, 0048, 0155) show the deficit **growing over the next two to four decisions** (0155: +2, +3, +3, +4; 0060: +2, +4, +6; 0048: +2, +3, +4). The window prices one round, then each next window re-optimises from scratch and does not reuse the shared structure it was bought for: the price is correct locally and wrong one round later. -> motivates idea S (price after one additional replanning step).
- `qr` bundles exist at 58 of 710 train states but reach a plan list at 9; bundles are drawn from the 8 **most expensive** targets while the window holds the 3 **cheapest**, so the shared quotient is rarely in the window that is optimised. -> motivates idea A (choose the partner by a cheap relation to the committed goal **before** forming the window, so the partner is by construction in the window).

### Two frozen ideas (both deterministic, defined in `src/santa/pilot3_generators.py`)
- **A. Partner window (proposal change, scoring unchanged).** At a decision with committed goal t and base window [t, g2, g3]: partner u* = remaining target with a cheap target difference d = |t-u| (pool cost(d) <= 2), minimal key (cost(d), price(u), u), u not already in the window, with a valid plan list (`pulse_sbalt.alternatives`, nalt 8). New window [t, g2, u*] (window size 3 unchanged, last base goal replaced). Plan lists are the **unchanged base lists** (no extras), exact union scoring, node cap 200k. Same anchor (slot 0 of t's list), same candidate cap (nalt 8), no new generation beyond one extra list for u*.
- **S. One-step-replanning price (scoring change, proposals identical to the pilot-wave `chain` family).** Lists = base + at most 3 chain extras per goal (`rank_generate.alternatives_ext(families=("chain",))`, unchanged). Candidate first actions, distinct by **value set**: C (control, exact window cost over the base lists), P (exact window cost over the extended lists), F (best chain extra of t: first appended extra). At most 3 candidates. If only one distinct candidate exists, S = C. Otherwise each candidate X is committed, **one additional control replanning step X2** is taken (`G.decide` with base lists, exactly the control rule), and X is priced `len(defs) + sum over remaining targets of the single-target plan price (pwidth 2) at the next decision`. Lowest price wins, ties go to C.
- **P (reference, not an idea): extended lists + window-cost scoring** = the pilot-wave `chain` arm. One-factor split: P vs C isolates the proposal change; S vs P isolates the scoring change (same lists); A vs C is a different proposal change with scoring unchanged. P is evaluated on the same control trajectory and tails but carries no gate.

### Control and measurement
- Control C = `rank_manifest.run_loop(nalt=8, window=3, mode="exact")`, all arms evaluated at every state of the **control trajectory** (one hooked pass per puzzle; the hook returns `{"steps": dec.steps}` when the anchor wins so run_loop does not re-solve the window; otherwise explicit defs). Same anchor, same nalt/window/node cap, same pool and continuation for control and arms.
- **A changed first commitment** = at some state of the control trajectory the arm's committed action has a different **value set** than the control's (pure recipe-order or tie permutations of the same set do not count). Gate per idea: fewer than 5 of 24 train puzzles with a changed first commitment -> that idea stops before any downstream test. P has no gate. Counted per idea against its own control; also reported: strict-better-under-own-score counts where defined.
- Logged per state: eligibility (A: partner exists; S: extras in t's list / window, candidates), proposals generated (generator counters), distinct executable first actions (distinct value sets among {C, A, P, S}), actual commitments (changed flags), elapsed CPU per component (control, P, A, S, lookahead, generation), legality of every candidate action (`legal_witness`: positive integers <= value limit, operands only starts, pool values or earlier definitions of the same action, exact division, no duplicate values).
- **Downstream test (validation, only for ideas that clear the gate; second freeze commit before it).** Each arm is forked at its first changed state (arm action forced), then continues with the arm rule at **every** later decision (A: partner window; S: lookahead price; P: extended lists). Lengths: `rank_schedule.schedule_squeeze` (R8) on the final DAG for **both** control and arm, seeds 0 and 1 (identical when the squeeze orders fit exactly; averaged by puzzle), every program re-verified with `check_program`; `info["failed"]` reported. Three differences, arm minus control, reported separately: **immediate** = definitions in the first changed action (and value-set difference); **next-window** = pool definitions (and remaining targets) at the second and third decision after the first change vs control at the same decision index; **final** = verified R8 length (and virtual length). W/T/L, sum, mean, bootstrap over puzzles (2000, seed 0), largest win, largest loss, sum **without the largest win**. Hindsight minimum over {control, arms} per puzzle is diagnostic only. Rule: **defer** unless savings (R8 physical, validation) stay negative (shorter) after dropping the largest win.
- CPU: hard cap 900 CPU-s in `ledger.jsonl` (warm-up, profile, dev, tests, train, validation, R8, failed runs). Lanes: bench 2 and 3 via `flock -n` + `taskset`, chunks < 15 min. Seeds 0/1 only enter R8; everything else is deterministic.
- Mathematical motifs worth a future LLM-assisted generator will be listed at the end (no paid calls, no execution of generated code, no evolutionary search).

## Train novelty gate (24 practice-train puzzles; first-commitment screen on the control trajectory; no downstream lengths)
Command: `flock -n bench<2|3>.lock taskset -c <2|3> python3 scripts/pilot3_generators.py run --split train --arms A,S,P --cpu-chunk 550` (one chunk, lane 2). Control reproduces the pilot-wave control on all 24 puzzles: per-decision state hashes, base-action hashes and virtual lengths identical. CPU for the whole train screen 283 CPU-s (construct 243, control window selection 39, P generation+selection 30, S lookahead 10, A 0.1; the arm overhead is small because the lists are extended at only 35 of 710 states and the partner is eligible at 17).

| arm | puzzles with a changed first commitment (value set) | changed states | gate (>= 5) |
|---|---|---|---|
| A partner window | **3** (0075, 0091, 0143) | 3 | **FAIL: A stops, no downstream test** |
| S one-step price | **13** | 26 | pass |
| P extended lists, window cost (reference, no gate) | 9 | 10 | n/a |

- A: partner eligible at 17 of 710 states (8 puzzles), window changed at all 17, committed action changed at 3. The cheap target difference exists rarely; where it exists, a base-list window almost never changes t's plan. Idea A is reported negative at the novelty gate.
- S: 36 states have more than one distinct executable candidate (distinct first actions per state: 1 at 681, 2 at 26, 3 at 3); the lookahead price prefers a non-control candidate strictly at 26 of them (F 20, P 6, control kept 10: 8 of these are ties). 75 lookahead evaluations, 10 CPU-s. All 2,840 candidate actions passed `legal_witness` (0 violations).
- Data: `docs/plans/pilot3_generators-data/rows_train.jsonl` (sha256 `caa21ea42173a8c22a8e3df833fdfe8901c6f216eefbf3602af996ed41aec89d`), `summary_gate_train.json`.

## Second freeze (before any validation outcome): decision to proceed
Idea S passes the gate and is run on practice validation **unchanged** (rule exactly as defined above; no retuning after the train screen). Idea A is dropped by the stop rule. P is run on the same validation puzzles as the one-factor reference (extended lists with window-cost scoring); it carries no gate and is not a candidate. Outcomes known at this freeze: train first-commitment counts above only; no length of any arm on any split from this wave. S's committed action on 0007 produced a final +2 in the profiling run (disclosed earlier).

## Validation results (12 practice-validation puzzles, idea S and reference P; R8 `schedule_squeeze`, seeds 0 and 1, every program `check_program`-verified, `info["failed"]` false everywhere)
Command: `... run --split val --arms S,P --tails --cpu-chunk 550` (lane 2, 218 CPU-s), then `python3 scripts/pilot3_generators_report.py paired val`. Each arm is forked at its first changed state and continues with its own rule at every later decision. Control and arm lengths both use R8 (control 0113: virtual 277, R8 297, identical for every arm; no R8 failures; seeds give identical lengths on all 12 puzzles). Delta = arm - control (negative = shorter), seeds averaged by puzzle.

| arm | puzzles changed | R8 sum | W/T/L | sum without largest win | bootstrap 95% (sum, 2000 resamples of puzzles) | largest win | largest loss | virtual sum |
|---|---|---|---|---|---|---|---|---|
| **S** (one-step price, chain lists) | 7 of 12 | **+4** | 2/6/4 | **+8** | [-10, +18] | 0073 -4 | 0193 +4 | +4 |
| P (chain lists, window cost; one-factor reference) | 3 of 12 | **+7** | 1/9/2 | +9 | [-4, +23] | 0129 -2 | 0149 +7 | +7 |

Hindsight best of {control, S, P} per puzzle: -6 (diagnostic only, not deployable). Validation novelty counts (value-set changes of the committed first action): S 7 puzzles / 12 states, P 3 puzzles / 3 states (P reproduces pilot-wave chain: 0129, 0149, 0193).

Per puzzle (R8, control -> arm; immediate = first-action definitions arm minus control; next-window = pool definitions arm minus control at the 2nd decision after the change, remaining-target difference in brackets):
| puzzle | S immediate | S next-window | S final | P immediate | P next-window | P final |
|---|---|---|---|---|---|---|
| 0025 | +6 | +6 [-1] | +2 | | | |
| 0045 | +4 | +4 [-1] | +1 | | | |
| 0073 | +4 | +4 [-1] | -4 | | | |
| 0129 | +3 | +3 [-1] | -2 | +3 | +3 [-1] | -2 |
| 0149 | +1 | 0 [0] | +3 | -1 | -1 [0] | +7 |
| 0185 | +3 | +3 [-1] | 0 | | | |
| 0193 | +2 | +2 [-1] | +4 | +2 | +2 [-1] | +2 |
(unchanged puzzles are exact ties by determinism; `summary_paired_val.json` has all rows, third-decision deltas, virtual deltas and CPU.)

Reading:
- **Immediate**: every committed non-control action is longer than the control action (+1 to +6 definitions, 8 of 9 distinct value-set changes), by construction: it contains the partner target or its chain. Next-window: the **definitions deficit is kept one decision later at the same size and always one remaining target fewer** (each such action did complete one extra target), so the purchase is "one target earlier at the price of the extra definitions". Final: the deficit turns into a saving in 2 of 7 (0073 -4, 0129 -2), a tie in 1, a loss in 4 (+1 to +4).
- **The one-step price is a poor predictor**: at the first changed state the S price claimed an advantage over control of 15, 7, 2, 3, 12, 4 and 11 (sum 54) for 0025, 0193, 0045, 0129, 0185, 0149, 0073; the realised final R8 difference is +2, +4, +1, -2, 0, +3, -4 (sum +4). The remaining-target price sum counts each remaining target at its stand-alone plan cost, so a target that was just completed (cost 0) looks like a saving of its full plan, while sharing among the remaining targets is not credited to the control. The price is biased toward the candidate that finishes more targets, which is exactly the chain action.
- One-factor split (same lists, same anchor, same candidate cap): changing only the **scoring** (S vs P) changes 4 more puzzles (0025 +2, 0045 +1, 0185 0, 0073 -4 versus unchanged under P) and moves the validation sum from +7 to +4, i.e. 3 of the 11 saved instructions are not from scoring beyond P: on the three P-changed puzzles S gives 0129 -2 (same), 0193 +4 (P +2), 0149 +3 (P +7). The saving of S relative to P comes from 0149 (-4 vs P) and 0073 (-4); both are single puzzles. Neither arm beats the control.
- Arm CPU on the 7 changed puzzles 62 s vs 52 s control construct (+20%, including the lookahead; 35 lookahead evaluations on validation cost 7.5 CPU-s in total). Generation of chain extras is unchanged (P and S use the identical generator; 14.9 CPU-s over 361 states).

## Decision against the plan's rule
- **Idea A (partner window): negative at the novelty gate** (3 of 24 train puzzles change first commitment, rule requires 5). Not run downstream. A cheap target difference exists at only 17 of 710 states and it moves t's plan at 3.
- **Idea S (one-step replanning price): DEFER.** It clears novelty (13 of 24 train puzzles) but validation savings are not savings: R8 sum **+4** (longer), W/T/L 2/6/4, **+8** after dropping the largest win (the plan's rule: defer unless savings survive dropping the largest win; there is no saving to drop), bootstrap interval [-10, +18] straddles zero. Inconclusive on the sign for a deployable rule, negative as evidence for the price, n = 12.
- No default is changed, nothing is wired into the construction loop, nothing submitted. Validation is not pristine for chain-derived proposals (disclosed above); a positive result would have needed extra caution, the negative one does not.

## Motifs worth carrying into a future LLM-assisted generator (suggestions, nothing was generated or executed)
1. **Target-as-intermediate relations** `t = u +- d`, `t = u*q +- r`, `t = u/y` (chain, 17 of 710 train states even offer a cheap difference partner; chain extras exist at 35). They save definitions only when the partner is *also finished soon*, which the decision rule cannot tell. A generator should propose them together with a *commitment*: emit both targets' plans as one action (u then t) and let the price net both completions, rather than offering t's longer plan alone.
2. **Shared residual / common remainder**: two targets with equal `mod x` for a pool value x share `t - r`, `u - r`. Not tested here (A used differences only); a generator could propose the residual `r` and the multiples `t - r`, `u - r` as the shared helper bundle (pilot-wave qr had the right proposal rule but wrong window scope).
3. **Pairwise differences between cheap targets and large targets**: 0 of 7 chain-changed first actions on train used a target with price > 6 as partner; cheap-partner cases dominate.
4. **A better scoring target** than a sum of stand-alone prices: price the committed action together with the *pinned* next-window winner (joint DAG cost) rather than the per-target estimate; the realised/claimed ratio here was 4/54.
5. The family never fires on independent random puzzles in the train set (no cheap differences), so a generator should be conditioned on puzzle family or on measured pairwise cheapness.

## CPU ledger (hard cap 900 CPU-s)
Total **526 CPU-s** (`pilot3_generators-data/cpu_ledger.jsonl`, process totals including interpreter start, imports, numba/numpy warm-up and R8): warm-up `practice_0038` 0.3, profile and hash check `practice_0007` 22.5 (two runs, the first wrote to a wrong output path and was discarded), tests and smoke about 2, train screen 283.1 (24 puzzles, A, S, P), validation 218.1 (12 puzzles with tails and R8). Control construction is part of every pass. No timed LNS was run. Lanes: bench2.lock / `taskset -c 2` (both chunks; lane 3 was held by other workers). Dev runs used `taskset -c 0-1`.

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 -m pytest tests/test_pilot3_generators.py        # 6 tests, <1 s
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/pilot3_generators.py run --split train --arms A,S,P --cpu-chunk 550
flock -n /home/user/wt3/bench2.lock taskset -c 2 python3 scripts/pilot3_generators.py run --split val --arms S,P --tails --cpu-chunk 550
python3 scripts/pilot3_generators_report.py gate train; python3 scripts/pilot3_generators_report.py gate val; python3 scripts/pilot3_generators_report.py paired val
```
Versions: Python 3.13.18, solver base 4f6f26a, branch tip = this commit; manifest hash `39b05cb02807b42c`; seeds 0, 1 enter only through R8 (all else deterministic). sha256: rows_train `caa21ea42173a8c22a8e3df833fdfe8901c6f216eefbf3602af996ed41aec89d`, rows_val `2f83ad91966d9bf4a0933d2a6f4b584704f7f2566e67cd5c6bada31fb2570dc4`, summary_paired_val `de56d3fb9a573b138315ee18b2063f83bab0bfed84ba370bfff9d345247108fa`, summary_gate_train `60cf4a056edda5f7c5259cad98a3eb1b4f02789f5b8efc14c9ff4889fe2baddb`, summary_gate_val `f0b8ad242be0c051b7542cad2a5aef879bcaee063e27b34e934bfc813c5acedc`. Rows carry per state: state hash, control action hash and length, per-arm action hash/length/changed flag, distinct first actions, eligibility and candidate metadata, per-component CPU; per puzzle: control and arm virtual and R8 lengths, three-way deltas, CPU.

## Tests (`tests/test_pilot3_generators.py`)
Legal and illegal witnesses (foreign import, non-positive, duplicate value, inexact division); exact division accepted and inexact rejected; **cyclic imports** (65 via 130 and 130 via 65 in one window: each extra plan is self-contained and legal, the union fixture loads, the committed plan replays legally); **zero coverage** (no cheap difference: `pick_partner` is None, rates are 0.0 without division errors, arms equal control when nothing is eligible); deterministic partner tie-break; duplicate value sets are covered by the inherited `tests/test_rank_generate.py`.

## Limitations
- Validation n = 12, nine of the twelve first-change forks involve only one or two changed states; all conclusions exploratory. Training-set downstream lengths were not measured (not required by the plan; saved CPU).
- A's relation is only the target difference with cost <= 2; the shared-residual variant of the plan's option was not tested. The A eligibility bound was loosened from 1 to 2 after seeing eligibility (not outcome) on 0007.
- S's candidate set is {C, P, F}; a wider candidate set or a joint two-target action was not tried (cap kept equal to the pilot wave).
- CPU of the arm tails includes the control-prefix share; control CPU is the control construct only; readings vary about 20%.
