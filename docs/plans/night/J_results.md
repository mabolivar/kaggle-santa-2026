# Night lane J: two-stage lookahead (B) vs R0 + matched restarts (A), final results

Dispatch key: santa-pr1-night-J-v1. Branch: night/two-stage (base 375e23b). Freeze commit: d0568a7 (manifest `docs/plans/night/J_manifest.json`, frozen before any outcome; smoke tests were run on debug parent practice_0038 only). Eval ran on core 3, single-threaded, from 03:13:15 to 04:04:51 UTC. All nine parents were completed in frozen order with both seeds and no stops. Scope: this is a practice development screen. It makes no scored or portfolio claim.

## Final table (post-LNS = 30 s value_lns.improve, seeds 0/1; savings = A mean − B mean, positive means B is better)

| parent | inc | plain R0 | A pre | B pre | B choice | T_B CPU | A restarts elig/run | A post s0/s1 (mean) | B post s0/s1 (mean) | save pre | save post | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0075 | 184 | 183 | 180 | 179 | s2/alt/independent *2nd* | 162 | 14/15 | 173/176 (174.5) | 176/177 (176.5) | +1 | -2.0 | - |
| 0158 | 221 | 212 | 212 | 208 | s2/alt/independent *2nd* | 253 | 15/16 | 206/204 (205.0) | 197/203 (200.0) | +4 | +5.0 | - |
| 0111 | 167 | 161 | 158 | 161 | s1/root/independent | 163 | 14/15 | 154/153 (153.5) | 151/151 (151.0) | -3 | +2.5 | - |
| 0094 | 129 | 128 | 128 | 128 | s1/root/joint | 113 | 14/15 | 121/122 (121.5) | 121/122 (121.5) | +0 | +0.0 | same program (shared LNS) |
| 0046 | 254 | 254 | 254 | 254 | s1/root/baseline | 28 | 0/1 | 251/252 (251.5) | 251/252 (251.5) | +0 | +0.0 | same program (shared LNS) |
| 0059 | 135 | 132 | 129 | 129 | s2/alt/joint *2nd* | 117 | 14/15 | 109/113 (111.0) | 117/119 (118.0) | +0 | -7.0 | - |
| 0007 | 93 | 93 | 91 | 91 | s2/alt/independent *2nd* | 34 | 11/12 | 78/78 (78.0) | 82/78 (80.0) | +0 | -2.0 | - |
| 0060 | 238 | 229 | 229 | 229 | s1/root/joint | 220 | 14/15 | 226/226 (226.0) | 226/226 (226.0) | +0 | +0.0 | same program (shared LNS) |
| 0012 | 234 | 228 | 228 | 226 | s2/base/joint *2nd* | 221 | 15/16 | 226/226 (226.0) | 222/222 (222.0) | +2 | +4.0 | - |

- Parents complete: 9/9; missing: none; stop events: none
- Totals pre-LNS: plain R0 1620, A 1609, B 1605 (B vs plain R0 +15, B vs A +4)
- Totals post-LNS seed means: A 1547.0, B 1546.5; savings B vs A +0.5 (0.03% of A)
- Winning parents (B strictly better post-LNS mean): 3 ['0158', '0012', '0111']; losing: 3; ties: 3
- Savings without largest win (0158 +5.0): -4.5; without top two: -8.5
- B chose a genuine second choice (stage 2, nonbaseline second commitment) on 5/9 parents; savings on those parents: pre +7 of +4, post -2.0 of +0.5 (fraction -4.00)
- Branch failures: {'invalid': 0, 'finished_after_ceiling': 0, 'not_started_ceiling': 0}; LNS CPU/wall flags (>10%): 0; validity issues: 0; replay mismatches: 0 []
- Decision gates: >=3 wins True; positive without largest False; no validity issues True -> STOP deeper rollout expansion (no incremental gain)
- Ledger total process CPU (incl. this report): 3118.8 / 12,600

## Reading

- **Pre-LNS.** B's second stage beats plain R0 by 15 writes in total (1620 → 1605). It chose a genuine second commitment on 5 of 9 parents. Matched restarts at the same construction CPU recover most of that gap: A totals 1609, so B leads A by only 4 pre-LNS writes.
- **Post-LNS.** The pre-LNS lead does not survive LNS: totals are A 1547.0 vs B 1546.5 (+0.5). There are 3 wins (0158 +5, 0012 +4, 0111 +2.5), 3 losses (0059 −7, 0075 −2, 0007 −2) and 3 ties (0094, 0046 and 0060). In all three ties both arms chose the same program, so they shared one LNS run per seed.
- **Attribution to second choices.** On the 5 parents where B picked a genuine second choice, the post-LNS savings sum to −2.0, against +7 pre-LNS. That makes the fraction of total post-LNS savings (+0.5) due to second choices negative. The 0111 win comes from B's stage-1 fallback, which is the same program as plain R0, while A picked a shorter restart (158). So this win reflects LNS response, not lookahead. As with R0's 0155 reversal, a shorter pre-LNS opening is unreliable as supervision for the final score.
- **Decision gates.** At least 3 wins: yes (exactly 3). Positive total without the largest win: **no** (−4.5; −8.5 without the top two). No validity issues: yes (0 invalid branches, 0 ceiling truncations, 0 covers-mismatch flags, 0 LNS CPU/wall flags, 0 replay mismatches over every saved program).
- **Verdict: STOP deeper rollout expansion.** The second stage gives no incremental post-LNS gain over matched restarts on this sample.

## Costs and failures

- Process-CPU ledger total: **3,118.8 of 12,600 CPU-s**. This covers smoke tests, warm-up, construction, restarts, LNS, replay and the report. The remaining budget is not transferred.
- B construction (T_B) ranged from 28 to 253 CPU-s per parent; no parent reached the 360 CPU-s ceiling. A's construction is R0 plus matched restarts. A's actual CPU includes the one overshooting restart per parent, which is charged but not eligible.
- Root menus had 8 plans on every parent except 0075 (7) and 0046 (1, baseline only: there was no nonbaseline alternative, so stage 2 evaluated only the baseline successor's single plan). Stage 2 ran 16 completions on each of the other parents. The reuse rule matched 2 cached continuations per parent: the builder continuation at each kept successor.
- Branch failures: 0 invalid, 0 finished after the ceiling, 0 not started.

## Artifacts

- Rows: `docs/plans/night/J_eval/rows.jsonl`, containing per-parent menus, stage-2 lengths, distinct successor keys, discarded first plans, the restart log, LNS stats and issues.
- Programs: `docs/plans/night/J_eval/programs.jsonl`, with each arm's chosen pre-LNS program, post-LNS programs per seed and the plain R0 program. Each entry has its length and full sha256, and every one was replayed with check_program by the report.
- Events and stop log: `docs/plans/night/J_eval/events.jsonl`. Eval stdout: `docs/plans/night/J_eval.log`.
- Teacher-training records: `docs/plans/night/J_records/<parent>.jsonl`. These hold complete state/action/length records: state records, menus, each evaluated plan's successor key, the completed program, its length and sha256, and CPU. They have **not** been fed to R2.2 or any other lane.
- Ledger: `docs/plans/night/J_ledger.jsonl`. Runner: `scripts/night_j_two_stage.py`. Report: `scripts/night_j_report.py`. Smoke tests: `docs/plans/night/J_test/`.

## Next bottleneck

Construction-side lookahead moves pre-LNS length, but the 30 s LNS absorbs or reverses those differences. Wall-timed LNS variance of ±4–8 writes per parent (for example 0059: 109/113 vs 117/119 from equal-length starts) is larger than the second-stage signal. Any further opening-search work would need an LNS-aware objective, or more LNS seeds per parent to resolve effects this small. That needs a new protocol and authorization; none is proposed here.
