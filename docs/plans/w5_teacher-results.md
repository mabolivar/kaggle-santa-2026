# Wave 5 T: exact Pulse macro-action teacher (results, in progress)

Branch `wave5/teacher`. Stem `w5_teacher`. Code `src/santa/w5_teacher.py` (ProofTeacher, HSolver, physical_tiny_labels),
tests `tests/test_w5_teacher.py`, ledger `docs/plans/w5_teacher-data/ledger.jsonl`.

## Frozen sampling rule for L's actual student states (written BEFORE labelling)
Source: L's `probe_traces.jsonl` (wave5/learn @ 0188243), 111 ordinary `chooser='student'` decision records on
practice_0038 (9), practice_0058 (64), practice_0106 (38), copied to `docs/plans/w5_teacher-data/l_probe_traces_src.jsonl`.
States are rebuilt by replaying the chosen plans from `root_state` in integer step order; `state_key` must equal the
record's (a mismatch is a `transfer` failure, counted).
Strata by number of remaining targets: `le3` (<=3), `4to8`, `gt8`.
1. Pre-decision menu (the menu the student saw, as recorded) is labelled for EVERY state in `le3` and `4to8`, and for
   `gt8` states with `step % 8 == 0`.
2. Fresh menu at the student's actual successor (GroupGenerator, `menu_max` 8, via `w5_loop.checked_menu`) is labelled
   for the fixed subset of states with `step % 2 == 0` among those labelled in 1, whose successor is not done.
3. Caps (unchanged from v0): helper-oracle solve cap 2.0 CPU-s (0.4 for a successor when the parent has no witness),
   kmax 8, group_max 4, full_max 3, singleton-group fallback for plans that mention the baseline target.
4. No retries, no extra seeds, no cap changes after seeing outcomes.
Metrics: coverage = fraction of labelled plans EXACT or BOUNDED-separated (informative: regret_lo > 0 or regret_hi <
the structural bound), per stratum and per scope/status; strict preferences = ordered pairs (a, b) in one menu with
regret_hi(a) < regret_lo(b); student error = chosen plan with some alternative whose regret_hi < the chosen regret_lo;
regret>1 = rows with certified regret_lo >= 2 or EXACT >= 2.

## What the teacher is (v0, `ProofTeacher`)
Objective: committed writes in the retained relaxed model, `regret = k + V(s') - V(s)`, always in [0, k].
Engine: `helper_pulse.decide` (exact helper oracle) over a target group G, `V_G = |G missing| + H_G` (H = non-G helper
writes). Iterative deepening gives a certified lower bound on H after every excluded budget; a witness gives an upper
bound. Rows combine `regret_G = h_G + H_G(s') - H_G(s)` with the structural ties `H(s') <= H(s) <= H(s') + h_G`.
Exchange certificate: a plan whose writes all produce remaining targets has regret 0 EXACT (no search; relaxed_full).
Proof status: EXACT (lo == hi), BOUNDED (hi < k, structural or searched), UNKNOWN (regret_lo = regret_hi = None; a
timeout never becomes a loss). Scopes: `relaxed_full` (G == all remaining, remaining <= 3, or pure plans),
`relaxed_group` (G = baseline targets + most-mentioned menu targets, <= 4; row field `group`),
`physical_tiny` (`physical_tiny_labels`, exhaustive physical graph on tiny fixtures; regret >= 2 and dead ends occur).
Singleton-group fallback: if the common group is not EXACT and the plan mentions the baseline's target, the same plan is
re-evaluated with G = {baseline target}; row field `group_fallback = "group_fallback_singleton"`. Rows are
conditional on that ONE target; they say nothing about the other targets.
Rollout costs (`w5_stubs.RolloutTeacher`, NOT_A_PROOF) are not mixed into these rows.

## Engineering findings (negative evidence, not interface blockers)
* `bidir_exact` (Wave 4 relaxed solver) timed out on 33/33 single-target probes at cap 3..builder cost on 0038 at 20..28
  values (limits ~1e6), and OOM-ed on 0058: unusable at practice limits. Replaced by `decide`.
* `decide` excludes helper budgets 0..2 in <= 1.2 s at 100 values and 0..3 in ~2 s at <= 30 values, then times out.
  Builder prices are 4..21 writes per target (H >= 3..), so exact V is out of reach on hard states; ceiling probe
  (`ceiling.json`): 0058 last target with 243 values and builder cost 9, H >= 2 at 5 CPU-s and H >= 3 at 20 CPU-s, no
  witness; 0038 (32 values, 2 remaining, builder cost 5): EXACT H = 3 (V one below the builder price) in 0.8 s.
* Per label() call: ~5 s on hard states (cap 2 s per solve, 0.4 s for successors without a parent witness), 0 s on cache
  hits, ~0.3 s when one target remains.

## Tests (`tests/test_w5_teacher.py`, 6 tests, plus `tests/test_w5_contract.py` green: 15 total)
Brute force (`w4_teacher.bfs_min_writes`) on tiny reachable states: 84-parent style fixtures (limits 3..8, random walks
0..2 writes, random legal 1..3-write commitments incl. detours and ties): every row EXACT and equal to brute force,
0 <= regret <= k, strict (regret > 0) and regret > 1 both occur; group-scope rows (incl. fallback) equal the group brute
force; pure plan certificate; ties keep all minimisers; node-capped searches yield BOUNDED/UNKNOWN, never an EXACT
positive regret; physical_tiny is a separate scope with Bellman bounds and regret >= 2.

## Coverage at L's actual student states (`docs/plans/w5_exchange/w5_teacher/`)
111/111 L records rebuilt with equal `state_key` (transfer failures 0). Labelled per the frozen rule: 57 distinct
states (75 label events; a state labelled both as recorded and as a successor is counted once), 427 distinct
(state, plan) rows. Files: `labels.jsonl` (w5_contract.dumps), `states.jsonl` (index: parent, step, role, stratum),
`SHA256SUMS` (labels sha256 `b5b6217f5da16a0c70fb54333f9c958ff3146e47dd9f83f8a33edee9e49d20e4`; states
`b5a975a8cc0fa7356daff0b0573633e9b950e1e816e5064785184e98d80ad277`). Analysis: `w5_teacher-data/analysis.json`.

| stratum | states | plans | EXACT | BOUNDED (structural only) | UNKNOWN | strict-pref pairs (states) | student certified worse |
|---|---|---|---|---|---|---|---|
| le3 | 16 | 102 | 22 (22%) | 21 | 59 | 31 (5) | 2 of 15 states |
| 4to8 | 21 | 168 | 43 (26%) | 35 | 90 | 62 (10) | 3 of 21 |
| gt8 (sample + successors) | 20 | 157 | 13 (8%) | 33 | 111 | 16 (3) | 0 of 10 |
| all | 57 | 427 | 78 (18%) | 89 | 260 | 109 (18) | 5 of 46 |

* Scope of the EXACT rows: 111/558 raw label rows are singleton-group fallback rows (conditional on the baseline's one
  target), 6 are relaxed_full, the rest of the EXACT rows come from the common group; pure-plan exchange certificates:
  0 occurrences (no menu plan wrote only remaining targets). So the strict preferences and "student errors" above are
  differences in Q conditional on the baseline's target (or the <= 4 target group), NOT whole-puzzle regret proofs.
* BOUNDED rows are structural (`hi = h_G < k`), none has `regret_lo > 0`; they never separate plans. Coverage defined as
  EXACT or BOUNDED-separated is therefore the EXACT share: 18% overall.
* Regret above one: 52 of the 78 EXACT rows have regret >= 2 (analysis.json `regret_gt1_certified` 52, `exact_regret_ge1` 59,
  `exact_zero` 19). Regret is not confined to {0,1} for k-write commitments by construction; most partial plans that do
  not shorten the conditional target cost have regret = k.
* Student errors: the chosen plan is certified worse (some alternative with regret_hi below its regret_lo) in 5 of 46
  states that had a student row (le3 2/15, 4to8 3/21, gt8 0/10). The student (L's) mostly picks the baseline/cheap plan.
* gt8 states: EXACT only 8%; on 0058/0106 early states every non-baseline plan is UNKNOWN.

## Rewind and recovery (forced_stress plumbing, StubStudent continuation; 9 corrections, CPU 120-ish in the ledger)
Chooser is `forced_stress` (first non-baseline plan), NOT an ordinary student choice. Continuation = StubStudent for both
branches. `teacher_branch` executes the expert = min `regret_hi` (None sorts last, ties baseline): uncertified in 8/9
(expert = baseline or an `independent` plan with BOUNDED [0,k-1]); certified EXACT regret 0 in 1/9 (0038 step 5).
| parent step | rem | stress (student) branch | expert branch | original builder len |
|---|---|---|---|---|
| 0038 s1/s2/s3/s5/s6 | 7/6/5/3/2 | 37/41/37/38/39 | 38/38/38/38/38 | 36 |
| 0058 s8/s24 | 22/6 | 244/250 | 247/247 | 247 |
| 0106 s8/s22 | 21/7 | 165/159 | 155/155 | 155 |
Reading: the rewound expert branch is shorter than the stress branch in 6/9 (recovery), equal in 1/9 (the certified one),
longer in 3/9 (0038 s1, s3: 1; 0058 s8: 3, i.e. the uncertified expert lost to the stress alternative). Gains over the
original builder: none from the teacher branch (it is baseline-like); the stress branch beat the builder only once
(0058 step 8, 244 vs 247, hindsight, uncertified, one sample, not a result). The StubStudent continuation itself costs
+2 on 0038 (38 vs 36), so continuation noise is of the same size as most differences. Sample sizes are 9; no claim.

## Failure counts by stage
* generation: 0 failures in the 37 successor menus asked for (GroupGenerator, checked_menu).
* transition (apply of the recorded chosen plan / menu validation): 0 of 111 states.
* proof: 0 exceptions; of 427 distinct labelled rows, 260 UNKNOWN and 89 structural-only BOUNDED, i.e. 82% of rows give no
  certified separation (timeouts or search budget; never an exact loss).
* transfer (state_key equality of rebuilt L states): 0 of 111 mismatches.

## CPU
Ledger total see `docs/plans/w5_teacher-data/ledger.jsonl` (about 1,130 process-CPU s at the time of writing; two early
probes are estimates and ran without taskset/flock).

## Scope of claims and recommendation
Claims are conditional: relaxed model, committed writes, group-conditional (<= 4 targets, or the baseline's single
target), unrestricted operands, caps 2 CPU-s per solve. No whole-program regret was proven on any hard parent; no
exact V(s) exists above ~30 values and H >= 4. Recommendation for this mechanism as a certified-label source: REDESIGN
(not stop). Exact labels exist at 18% of plans (higher near the end: 22 to 26% at <= 8 remaining targets), enough for a
plumbing and diagnostic study, not for training on hard early states, where every nonbaseline plan is UNKNOWN. Options:
per-target singleton labels with L-side aggregation, a restricted-pool exact tier on small pools, or a stronger
lower-bound oracle for H >= 3. Do not read the singleton rows as proof that the student's choice is globally worse.
