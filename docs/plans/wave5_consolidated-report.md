# Wave 5 consolidated report: joint construction, exact teacher and student

Date: 2026-12-18. Directive: issuecomment-7825425961 (copy in `docs/plans/wave5/`).

| Item | Reference |
|---|---|
| Integration branch | `wave5/integration` |
| Base | 48c64a6 |
| Freeze (manifest, contract, brief) | 7e53d3d, before any arm outcome |
| Addendum | `docs/plans/w5_addendum_G3.md` @ 8ff3275, before any dev_eval outcome |

Objective (fixed): **151,941 → ≤ 136,746**, which means saving at least 15,195 writes.

Marks used below: [C] means I re-derived it from committed rows or programs. [W] means the number is the worker's own report.

## Bottom line
- **Mechanism vs goal.** The plumbing works end to end. One mechanism shows a positive screen on practice: root lookahead over G's joint menu.
  - Nothing in this wave touches v19b. Wave 5 verified **0** savings on the portfolio, so **15,195 are still required**.
- **Root lookahead (R0).** On 3 dev_eval parents, R0 beats builder restarts given equal CPU on all 3 (3/0/0), by −13 writes in total, or −4 without the largest win.
  - Against the practice incumbents it saves −23 of 498 (4.6%).
  - This is a practice-builder baseline, not v19b, and it is not projected.
- **Exact teacher (T).** It certifies about 18% of plans at student states. Nearly all of those are conditional on a single target, and hard early states are uncertified.
- **Student (L).** Trained on those labels, it agrees with every held-out certified preference. Yet it is 8–11 writes worse than the builder on the one held-out parent where it ran.
  - Static and DAgger cannot be told apart at this label volume.

## Decision table

| Mechanism / row | Status | Evidence | Result vs own control | Decision |
|---|---|---|---|---|
| Contract + loop (G1 plumbing) | run | [C] Stepwise builder reproduces the incumbent sha on 0038, 0120, 0091 and 0058. 0058 seed 1: ordinary nonbaseline student decision, fresh successor menu, labels, rewind, two replayed programs. Artifacts in `docs/plans/w5_milestone/` | — | Keep as the shared harness |
| G generator v1/v2 (menus) | run | [W] Menus of 7.5–7.9 plans with a nonbaseline option at every state; 0 failures in 9 episodes. On 0058, alternatives are partial prefixes (targets cost 7–21 writes). 0106 does have some complete short alternatives | — | **Continue** as the menu source |
| G choosers: independent / joint (deployable, pilot = fit parents) | run (v1) | [W] Unchanged / independent / joint: 0038 36/38/36, 0106 155/155/171, 0058 247/247/243 | joint 1W/1T/1L, net +12 | **Stop** (no signal) |
| G hindsight best-of-menu (rollout, not deployable) | run | [W] Best alternative strictly shorter: 0058 5/5 sampled states (best −9), 0106 0/8, 0038 0/2. [C] All 8 programs replay with matching shas, and the 0058 step-0 238 regenerates at head. The restart control is valid at step 0 only (238 vs best of 7 restarts 245); at steps 8 and 12 the control is broken by a missing recency window | headroom on 1 of 3 parents | Motivated R0 |
| **R0 root lookahead** (dev_eval, G3, addendum B) | run, 3 of 8 parents (stopped at cap) | [C] Per parent, R0 / matched restarts at equal CPU / incumbent: 0143 144/145/148, 0180 138/141/147, 0091 193/202/203. All 6 programs replay with matching shas. One paired seed. The arm was chosen after the 0058 fit result | **3W/0T/0L vs matched restarts, −13 (−4 without 0091)**; −23 vs incumbents | **Continue**: propose an independent, frozen study (see below) |
| T exact teacher (relaxed_group / relaxed_full) | run | [C] On L's 57 student states: 427 distinct rows, 78 EXACT (18%), 89 structural BOUNDED, 260 UNKNOWN; 18 states with strict separation (0038 9, 0058 6, 0106 3). EXACT rows are almost all singleton-conditional. [W] Brute-force tests pass; the helper oracle times out at budget 3 on hard states | coverage too low on hard early states | **Redesign** as a label source |
| T rewind (forced_stress, plumbing) | run, n=9 | [C, recount] The expert branch is shorter than the stress branch in **5/9** (T wrote 6/9), ties 1, longer 3. The expert is certified in 1/9 | no gain over the builder | No claim |
| L static vs DAgger vs pairwise (certified, relaxed_group labels) | bounded diagnostic | [C] Run metrics recomputed from `diag.json`. Held-out agreement on 0058 is 38/38 for offline, static, DAgger 0.5 and DAgger 0, and 36–37 for pairwise. The metric does not separate the arms (the baseline wins 22 of 38 pairs). Replayed 0058 (seed 0): 258 for 4 arms, 255 for pairwise, against 247 | worse than the builder by 8–11 | **Stop** this formulation at this screen |
| L practice traces (untrained student) | run | [W] 231 decisions on 6 fit parents, 0 generation or transition failures | — | Harness only |
| G2 gate | met formally | 2 separating states in 34 menus at first, then 18+2 after T's rows | — | Disclosed in the addendum |

## G3 matched evaluation (addendum B)
- **Data:** rows in `docs/plans/w5_g3/rows.jsonl`; replayable programs in `programs.jsonl`.
- **Run cost:** R0 takes 43–84 CPU-s per parent, and each control gets equal CPU (8–9 restarts).
- **Equal-count control:** 145, 142 and 202. R0 also beats it on all 3.
- **The restarts alone** beat the incumbent by 3, 6 and 1, so part of R0's −23 is restart-type diversity. The matched comparison isolates −13.
- **Not run:** dev_eval parents 0188, 0155, 0135, 0023 and 0127 (coordinator cap), and manifest seeds 1–2. G3 also used no local search for any arm.
- **Scenario arithmetic only, not a projection.** 500 wins would need 30.39 writes per win. R0's per-parent gains here are 1–9 writes against matched restarts on practice parents, measured against a practice builder that is not v19b. No credible path to 15,195 is shown.

## Scope of proofs
- Every T certificate is in the retained relaxed model, for committed writes, conditional on a target group of at most 4 targets. Most EXACT rows are conditional on the baseline's single target.
- No whole-program regret was proven on any hard parent.
- physical_tiny covers tiny fixtures only.
- Rollout rows are always NOT_A_PROOF.
- Physical claims rest on full `check_program` replays.

## DAgger research-note checks (issuecomment-7825910750)
These are descriptive only. No extra runs were made for them.
- **Saved per decision record:** the pre-action state (`state_key`, `content_key`), the full menu, the chosen plan, the chooser, the generator and student names (the student name includes the weights hash), the `successor_key`, and the CPU.
  - **Missing:** separate fields for the proposed plan versus the executed plan under β-mixing. They live in L's own diagnostic rows, not in the contract records. The policy round is also not a field.
  - **Labels:** stored separately, keyed by `state_key` and `plan_id`.
- **Expert label when the student acts:** T's exchange labels were computed at the student's actual pre-decision states, and the student's choice was kept alongside them. 5 of 46 states show the student certified worse.
- **Re-query at the actual successor:** done in `w5_loop.correct` and G1, with a fresh menu at the successor.
  - Rewind branches are separate counterfactuals: their labels attach to the rewound parent, never to the successor.
  - Natural versus forced counts are kept apart:
    - 111 naturally visited student states, plus L's diagnostic roll-ins, which report new states per run;
    - 9 forced_stress rewinds (T), plus G1's single decision, which was natural.
- **Objective check:** the teacher's preferred committed cost against the final physical length, where both branches have full replays.
  - T's 9 rewinds: agree 5, tie 1, reverse 3. Only 1 of those is certified, and it is the tie.
  - G1: the uncertified expert branch is 398 against the student branch's 388, which is a reverse; both continuations are untrained.
  - L: certified agreement on 0058 did not carry over to program length, at 258 against 247.
  - Coverage of this check is tiny. The direction does not support the conditional relaxed regret as a proxy for physical length.

## Costs (process CPU-s; caps 1,800 for each worker and 1,200 for the coordinator)
| Lane | Ledger total (summed by me) | Notes |
|---|---|---|
| G | 1,316.7 | Within cap. The hindsight/restart work overran its 700-s sub-cap by about 260 s (disclosed by G) |
| T | 1,131.8 | Two early probes (about 106 s) are estimates and ran without taskset |
| L | 1,098.5 | The diagnostic used 666.7 of its 700 cap |
| Coordinator | **1,218.6** | **19 s over the 1,200 cap.** The cause is the final full test suite plus the venv run (236 s). It includes about 170 s of pre-freeze probes (estimates) and 362 s for G3 |

## Failures and disclosures
- **Failures by stage:**
  - generation: 0;
  - transition: 0;
  - proof: dominant (82% of T rows give no separation);
  - transfer: 0 state_key mismatches; the label → length transfer failed.
  - L's diagnostic also logged 11 `RuntimeError`s from teacher queries (proof stage).
- **Row integrity:** L's `labels_L.jsonl` rows fail `W.loads`, because `stratum`, `parent` and `step` were added after hashing. Dropping them restores the hashes. All of T's exchange rows pass.
- **Correction to the G1 post:** "hard parents have no complete 2–6 write alternative" holds for 0058 only; 0106 has some.
- **Pre-freeze touch:** I ran the baseline reproduction (no arm) on eval parent 0091 before the split was frozen.
- **Rule timing:** the L-diagnostic resume threshold was fixed after reading T's summary counts, before my recount.

## Recommendation per mechanism
- **Continue:**
  - GroupGenerator menus as a candidate source.
  - **R0 root lookahead.** Propose an independent, frozen study: the remaining 5 dev_eval parents, paired seeds 0–2, and both arms with equal-CPU local search, since v19b-strength programs are post-LNS. The question is whether R0 still beats equal-CPU restarts there. The R lane's learned departures may share this menu (R2.1).
- **Redesign:** the exact teacher as a label source. Labels must bound whole-program length at mid-episode states.
- **Stop:** the independent and joint choosers, and certified-label DAgger on this label supply. The stop applies at this screen and is not a refutation of DAgger.

No follow-on wave, default change or submission. Wave 5 stops here. The parallel R (R2.1) and H lanes run separately under their own budgets.
