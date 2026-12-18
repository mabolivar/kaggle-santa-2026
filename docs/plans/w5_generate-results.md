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

Negative evidence: on 0058/0106 every target costs 7+ writes in the builder's pricing, so no complete alternative within
6 writes exists; alternatives are partial prefixes or interleaved starts covering 0 targets. Joint selection won 4 writes
on 1 of 3 parents (0058), lost 16 on 0106, tied on 0038; independent never helped. No shared-intermediate (gcd/ratio/
shared-e) plan with 2+ covered targets fired on 0058/0106 (residuals ~1e10, not cheap). Hindsight best-of-menu not measured.
Recommendation: redesign (menu content, not chooser tuning): partial prefixes do not express sharing; need candidates
chosen by real re-pricing.
