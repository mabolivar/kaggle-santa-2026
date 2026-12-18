# w5_learn results (worker L), interim

Branch wave5/learn. Student: `santa.w5_learn.make_student(checkpoint_path=None, seed=0)`; numpy only, no teacher or builder_options calls at inference.

## Conventions (frozen before running)
Roll-in: one uniform per step, expert acts iff u <= beta (beta=1 expert, 0 student). Static arm = expert roll-in; DAgger(beta=1) is bit-identical to it (tested). Target = every plan not strictly separated from the minimum (ties kept); loss -log sum_O softmax. Certified = EXACT, or BOUNDED, scope relaxed_full/relaxed_group/physical_tiny; a menu is usable only if every plan is certified. Rollout labels (NOT_A_PROOF) are never used for G2, practice fitting or the pairwise arm. Pairwise weight = lo_j - hi_i for strictly separated pairs only. Stress rows (chooser forced_stress) kept apart from student rows. Failure stages: generation, transition, proof, transfer.

## Fixtures (tiny w4 release table teacher, SHA256 verified; mid-size synthetic parents with exact relaxed BFS teacher; train fraction only)
Fit/eval parents: tiny 42/21, mid 45/21 (own hash split inside the train fraction). 3 iterations x 60 (mid) queries, 30 SGD steps per iteration, seeds 0-2, StubGenerator. Data: docs/plans/w5_learn-data/fixture_arms_{tiny,mid}.json.
- Pairwise weights: tiny and mid both have two certified magnitudes ({1,2}), so the weighted arm is meaningful there (the k-write regret lies in [0,k]); one-write regret would be binary.
- Eval (eval parents, 17 informative decisions on mid, 4 on tiny): every arm and beta chooses optimally on 16/17 (mid) and 4/4 (tiny); mid W/T/L vs the builder 0/20/1 for all arms (152 vs 151 writes; the single loss is the same parent). Stress deviations: extra regret after the deviation is 0 for both student and baseline continuations (no recovery signal; the relaxed fixtures cannot lose later).
- Reading: the fixtures validate plumbing and the matched design only. They have no headroom (the builder is optimal on nearly every informative state), so there is NO evidence either way on static vs DAgger vs pairwise. This is not a DAgger result.

## Practice (G2)
- Live successor traces on fit parents (untrained init student seed 3, GroupGenerator v1, fresh menus at every actual state, program replayed with finish/check_program): practice_0038 (9 decisions, 9 nonbaseline, committed 43 -> replayed 41), practice_0058 (64, 50, 310 -> 301), practice_0106 (38, 33, 197 -> 193). Generation/transition failures: 0 of 111 decisions. Part 1 of G2 (>= 3 fit parents) holds. Traces: docs/plans/w5_learn-data/probe_traces.jsonl.
- Certified labels at actual student states: 0 parents. T's label() has not landed on this branch; RolloutTeacher labels are NOT_A_PROOF and excluded. Failure by stage so far: generation 0, transition 0, proof: all 111 student states uncertified (no certifying teacher available), transfer: not measurable. This is an interface blocker, not a negative DAgger result. Practice fitting not started.

## CPU
Ledger total 431.8 CPU-s of 1530 usable (docs/plans/w5_learn-data/ledger.jsonl).

## Recommendation
Continue, pending T: swap teacher_for to T's label(), run the G2 label probe on fit parents, then the bounded static vs DAgger diagnostic if >= 2 parents have certified labels at student states.

## Sampling rule for further practice trajectories (fixed before seeing any T label)
- Ordinary trajectories: student seed 3 (init), GroupGenerator v1, full episodes from the root, on the next fit parents in manifest order after the probe parents: practice_0075, practice_0158, practice_0111 (no label seen for any of them; no parent is chosen by label availability). Together with 0038/0058/0106 this is 6 fit parents.
- Query states are stratified by remaining targets at the state: <=3, 4-8, >8. Within each stratum take all states for <=3 (late states, where certificates are expected), and every 4th state (by step order, starting at the first) for 4-8 and >8. Same rule for every parent; no state is chosen after looking at a label.
- Stress rows (chooser forced_stress) are collected separately and only if G2 holds; they never count toward G2.
- ProofTeacher is called by L only on states T has not labelled, ledgered.
- Budget amendment (written before any label of these parents was seen): stratum >8 takes every 8th state instead of every 4th. Hard stop of 450 CPU-s for this labelling run. States already labelled by T (probe_traces of 0038, 0058, 0106) are reused from T's exchange, not relabelled by L.

## Practice labels at actual student states (L's own ProofTeacher calls, stratified rule above)
Traces: 6 fit parents, student seed 3, GroupGenerator v1 (0038: 9 states, 0058: 64, 0106: 38 labelled by T's exchange, not L; 0075: 35, 0158: 52, 0111: 33 labelled by L). No generation or transition failure in 231 decisions. L queried 34 menus on the three new parents (T's exchange rows for the first three parents had not landed on this branch):

| Stratum (remaining targets) | Queried | Menu fully certified | Strictly separating (informative) | Uncertified (some UNKNOWN) |
|---|---|---|---|---|
| <=3 | 15 | 5 | 2 | 10 |
| 4-8 | 7 | 0 | 0 | 7 |
| >8 | 12 | 2 | 0 | 10 |

Per parent (certified menus / strictly separating): 0075 3/0 (all certified menus are ties), 0158 2/1, 0111 2/1. Both informative states are in the <=3 stratum with exact rows: baseline regret 0 versus two 2-write plans at regret 1. Only 8 of 254 label rows are EXACT; most rows are UNKNOWN or BOUNDED [0,k-1].
Failure counts by stage over the 34 stratified queries (proof stage dominates: 27/34 menus uncertified; generation 0, transition 0; transfer: certified menus occur only when <=3 targets remain or the menu is tiny).

G2 verdict: formally met on 2 parents (0158, 0111) with certified strictly separating labels at actual student states, but with one such state per parent. That is 2 informative training examples out of 120 student states on 3 parents (34 queried), far below what a static vs DAgger comparison can use. The bounded diagnostic (beta 1/0.5/0, seeds 0-2) was therefore NOT RUN: expert roll-in needs certified labels at every roll-in step, which exist only in the last <=3 targets of a 30-60 step episode. Reported as unrun at the proof stage, not as a DAgger result. Nothing was trained on winning states only; no practice fitting was done.

## Bounded diagnostic protocol (frozen before any training; resume rule: addendum G3 section A)
Scope of every label below: nearly all EXACT rows are conditional on the baseline's single target (group_fallback), scope relaxed_group, not whole-puzzle proofs.
- Labels: T's exchange rows (deduplicated by (state_key, plan_id)) plus L's labels_L.jsonl rows, joined to the saved student traces (menus of the state, plan_id). A menu is a usable example only if every plan in it is EXACT or BOUNDED with scope relaxed_full/relaxed_group/physical_tiny; uncertified menus are never trained on as losses, only counted.
- Parent split within fit (frozen): train = practice_0038, 0106, 0158, 0111; held-out = practice_0058, 0075. (0058 is the only held-out parent with strictly separating states; 0075 has certified ties only.)
- Base data D0 = certified examples on the train parents from the init student's traces (seed 3), identical for all arms.
- Arms (seeds 0,1,2; same init per seed, same start states, same u draws, same queries per iteration = 4 labelled states x 3 iterations, same 30 SGD steps x batch 8 per iteration): offline control (D0 only, no new states), static (beta 1 expert roll-in), DAgger beta 0.5, DAgger beta 0, cost-weighted pairwise at beta 0.5. DAgger beta 1 is the static arm bit for bit (tested), not re-run.
- On-policy states: roll-ins start from train-parent traced states with 1..6 remaining targets (every 2nd in (parent, step) order; seeded permutation), labelled by ProofTeacher with a 25 CPU-s cap per run (cache hits free); a roll-in ends after its queries. Expert = certified plan with min regret_hi; when the expert is drawn at an uncertified state, the builder baseline plan is played (disclosed reference policy). Student roll-in steps use the current student.
- Held-out report: (a) agreement with certified preferences on held-out strictly separating states: top-1 in optimal set, and pairwise accuracy (plain and magnitude-weighted) over strictly separated pairs; (b) full student episode (GroupGenerator, menus cached by state_key within the diagnostic) on 0058 and 0075 for seed 0 of each arm, replayed with finish/check_program, against the manifest incumbent length (0058: 247, 0075: 184); (c) recovery is reported separately: it needs certified labels after a forced deviation, which do not exist on practice (see counts), so it is measured only as the length gap after forced deviation if budget permits, otherwise unmeasured.
- CPU: at most 700 L CPU-s for this diagnostic; guards: labelling 300, episodes 330.

### Protocol amendment (made after seeing label counts, before any training or outcome)
Counts: menus that are fully certified AND strictly separating: 0038: 5, 0158: 1, 0111: 1, 0058: 0, 0106: 0 (0058 and 0106 have strictly separating pairs only in menus where other plans are UNKNOWN). Training data (D0 and on-policy) therefore stays "fully certified menus" for every arm (matched, unchanged). The held-out agreement metric is amended to pair level: every certified strict pair (hi_i < lo_j among EXACT/BOUNDED rows) from any labelled held-out menu counts, since a pair claim needs no statement about the rest of the menu. Held-out top-1-in-optimal is not defined for partially certified menus and is not reported.

## Diagnostic results (data: docs/plans/w5_learn-data/diag.json; scope of all labels: relaxed_group, conditional on one target, not whole-puzzle proofs)
Counts. D0 (fully certified menus on train parents, init-student traces): 9 menus, 7 strictly separating (0038: 5, 0158: 1, 0111: 1); certified pair magnitudes {1: 18, 2: 12, 3: 13, 5: 1}, so cost weights vary and the pairwise arm is admissible. Held-out (0058, 0075): 38 certified strict pairs in 6 menus, all on 0058 (0075: none). 19 start states for on-policy roll-ins. Per arm and seed, 12 labelled queries; new certified examples added per run 2-6 (of which strictly separating 2-6, e.g. static seeds 0-2: 2/4/4 new examples). Uncertified menus per parent among labelled: 0038 4/9, 0058 28/28 (fully certified none), 0075 6/9, 0106 20/20, 0111 9/11, 0158 12/14.
Failures by stage over the diagnostic: generation 0, transition 0, proof: cap exhaustion and uncertified menus (counted per run in diag.json "fail_visited"), transfer: see below.

Held-out agreement with certified strict pairs (0058, 38 pairs in 6 menus, 3 seeds; pair-correct / 38):

| Arm | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| init (no training) | 35 | 8 | 29 |
| offline control (D0 only) | 38 | 38 | 38 |
| static (beta 1) | 38 | 38 | 38 |
| DAgger beta 0.5 | 38 | 38 | 38 |
| DAgger beta 0 | 38 | 38 | 38 |
| pairwise cost-weighted (beta 0.5) | 36 | 37 | 37 |

Weighted by certified magnitude (97 total): 97 for all plain-listed arms; pairwise 91/94/94. Reading: static, DAgger and the offline control are indistinguishable (the on-policy states add only 2-6 informative examples to 7 in D0), and the pairwise arm is not better (slightly worse). 22 of the 38 pairs have the baseline as the better plan, so a baseline-leaning scorer already scores well; the metric does not discriminate between arms.

Gain over the builder (replayed full programs through finish/check_program, seed 0 student, 0058, incumbent 247): init 247 (0 nonbaseline decisions = the builder), offline 258, static 258, DAgger 0.5 258, DAgger 0 258 (4 nonbaseline decisions each), pairwise 255 (7 nonbaseline). Every trained student is 8-11 writes WORSE than the builder on a held-out parent, while agreeing with 38/38 (or 36-37/38) certified preferences. 0075 episodes were skipped by the 330 CPU-s episode cap (0058 consumed it); no 0075 length claim. n = 1 held-out parent x 1 seed: no W/T/L claim.

Recovery: not measured. It needs certified labels after a forced deviation, and practice has no certified labels at the post-deviation states (counts above); the fixtures (previous section) show no recovery signal. Recovery is NOT conflated with gain; gain over the builder is negative here.

Negative evidence: (1) certified-pair agreement does not transfer to program length: relaxed_group-conditional preferences (single target) at <=3-remaining states are not a proxy for whole-program writes; (2) DAgger vs static is untestable at this label volume (2-6 new certified states per run); (3) hard states (0058, 0106) have no fully certified menu at all.
CPU: diagnostic 666.7 CPU-s (arms 313.4 + episodes 353.3), under the 700 cap; L ledger total about 1,100 of 1,800 (usable 1,530).

Recommendation: stop this learner formulation on practice. Not a DAgger refutation (labels too scarce, conditional scope); redesign would need labels that bound whole-program length (not single-target group regret) at mid-episode states.
