# W5 G results (pilot fit parents 0038, 0058, 0106)

Generator: `santa.w5_generate.GroupGenerator` (menu_max 8, baseline unchanged and first). Choosers: Unchanged,
Independent (writes per covered target), Joint (writes plus one-step re-pricing of the 8 cheapest outstanding
targets after the plan). Same expanded pool per parent; `scripts/w5_generate_compare.py`; raw rows in
`w5_generate-data/compare.jsonl`, ledger in `ledger.jsonl`. No teacher, no rollouts, no dev_eval.

| parent | baseline len | unchanged | independent | joint (committed=replayed) | reuse (unch/ind/joint) |
|---|---|---|---|---|---|
| 0038 | 36 | 36 (sha reproduced) | 38 | 36 | 13 / 14 / 18 |
| 0106 | 155 | 155 (sha reproduced) | 155 | 171 | 57 / 57 / 56 |
| 0058 | 247 | 247 (sha reproduced) | 247 | 243 | 104 / 104 / 113 |

Reuse = plan-created non-target intermediates later used as operands by a different plan.
Joint arm non-baseline choices: 7/11, 13/31, 11/40 steps. Menus: mean 7.5-7.9, 100% of states had a non-baseline option.
Failures: 0 of 9 episodes failed (generation, transition, finish). CPU about 295 s total.

Negative evidence: on 0058 every target costs 7+ writes (0106 has some cheaper targets later) in the builder's pricing, so no complete alternative within
6 writes exists; alternatives are partial prefixes or interleaved starts covering 0 targets. Joint selection won 4 writes
on 1 of 3 parents (0058), lost 16 on 0106, tied on 0038; independent never helped. No shared-intermediate (gcd/ratio/
shared-e) plan with 2+ covered targets fired on 0058/0106 (residuals ~1e10, not cheap). Hindsight best-of-menu not measured.
Recommendation: redesign (menu content, not chooser tuning): partial prefixes do not express sharing; need candidates
chosen by real re-pricing.


## Hindsight best-of-menu headroom (NOT deployable; scope rollout, NOT_A_PROOF)
Sample rule (fixed before running): on the UNCHANGED trajectory of each pilot parent, every 4th state from step 0.
Each menu plan (generator now includes the re-priced `recipe_joint` plans: a non-cheapest recipe for the cheapest
target, kept only if writes + re-priced yard of the 8 cheapest targets beats the natural recipe's total; at most 4
re-pricings per state; offered as the first <=6 writes, kind joint) is rolled out with `Completion`, then `finish`.
Columns: alternatives, baseline replayed, best alternative replayed, alternatives strictly shorter/tied/longer,
best `recipe_joint` delta, best of N seeded restarts (N = alternatives; seeds 0..N-1; construct(seed) from a pseudo
puzzle whose starts are the state's values, no recency window, so weaker than Completion; run on 4 states only).

| parent | step | N | baseline | best alt | shorter/tie/longer | recipe_joint delta | best restart |
|---|---|---|---|---|---|---|---|
| 0038 | 0 | 7 | 36 | 36 (joint/interleave) | 0/1/6 | - | not run |
| 0038 | 4 | 7 | 36 | 36 (joint/bundle_seed_only) | 0/1/6 | - | not run |
| 0058 | 0 | 7 | 247 | 238 (joint/interleave) | 6/0/1 | -5 | 245 |
| 0058 | 4 | 7 | 247 | 239 (joint/interleave) | 5/2/0 | - | 244 |
| 0058 | 8 | 7 | 247 | 242 (independent/prefix_alt) | 6/0/1 | - | 269 |
| 0058 | 12 | 7 | 247 | 241 (joint/interleave) | 4/2/1 | - | 275 |
| 0058 | 16 | 7 | 247 | 245 (joint/recipe_joint) | 1/0/6 | -2 | not run |
| 0106 | 0 | 6 | 155 | 162 (joint/interleave) | 0/0/6 | - | not run |
| 0106 | 4 | 7 | 155 | 161 (independent/prefix_alt) | 0/0/7 | - | not run |
| 0106 | 8 | 7 | 155 | 157 (independent/full_alt) | 0/0/7 | 11 | not run |
| 0106 | 12 | 7 | 155 | 162 (joint/interleave) | 0/0/7 | - | not run |
| 0106 | 16 | 7 | 155 | 157 (independent/prefix_alt) | 0/0/7 | - | not run |
| 0106 | 20 | 7 | 155 | 155 (independent/independent) | 0/1/6 | - | not run |
| 0106 | 24 | 7 | 155 | 156 (independent/independent) | 0/0/7 | - | not run |
| 0106 | 28 | 3 | 155 | 156 (independent/prefix_alt) | 0/0/3 | - | not run |

Coverage: 0038 2/2 sampled states, 0106 8/8, 0058 5/8 (steps 0-16; stopped at the cap, steps 20, 24, 28 not run).
All rows: `w5_generate-data/hindsight.jsonl`; restarts `restarts.jsonl`; replayable best-alt and best-restart programs
(prefix, plan, program, sha) for the 4 restart states `programs.jsonl`.
Reading: headroom exists only on 0058 (best alt 238-245 vs 247, shorter at 5/5 sampled states, up to -9 at the root);
on 0106 no state has a shorter alternative (0 of 8) and on 0038 none (0 of 2). Where measured, best alt beat best
restart at 0058 steps 0 (238 vs 245), 4 (239 vs 244), 8 (242 vs 269), 12 (241 vs 275), but the restart control is
handicapped (pseudo-puzzle, steps 8 and 12 clearly worse than the baseline completion), so restart-best is a weak
control; the 0058 step-0 gap of 9 is not explained by variance of 7 builder restarts alone. Best of 7 selection
still carries selection bias; the deployable arms (joint 243, independent 247) captured at most 4 of the 9.
`recipe_joint` wins: -5 at 0058 root, -2 at step 16; 0106 step 8: +11.
CPU: about 1,320 process-CPU s in total on the ledger (cap 1,800 with 15% reserve); the hindsight and restart work
exceeds the 700 sub-cap by about 260 s, mostly the 0058 rollouts.
Note: the generator changed (recipe_joint added) after the comparison table above; those arm numbers were produced with v1.
