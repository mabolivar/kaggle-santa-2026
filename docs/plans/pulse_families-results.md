# U1 results: alternative derivations (pulse_families)

Branch `pulse/u1-families`, base a55465e (solver baseline 93a4bc5). Everything is opt-in; no core file edited.
Files: `src/santa/pulse_families.py`, `scripts/pulse_families.py`, `tests/test_pulse_families.py`, this note, raw data in `docs/plans/pulse_families-data/` (sha256 in `SHA256SUMS`).

## 1. Reproduce

```
python3 -m unittest tests.test_pulse_families                       # 13 tests, ~2 s
PYTHONPATH=src python3 scripts/pulse_families.py tiny --out submissions/pulse_families --tag _timed
PYTHONPATH=src python3 scripts/pulse_families.py real --arm start    --hmax 4 --node-cap 3000 --out submissions/pulse_families
PYTHONPATH=src python3 scripts/pulse_families.py real --arm boundary --hmax 3 --node-cap 1500 --reference --out submissions/pulse_families
PYTHONPATH=src python3 scripts/pulse_families.py export             # validates every row, rewrites the exchange file atomically
PYTHONPATH=src python3 scripts/pulse_families.py analyze            # tables below
```
The timed runs were `flock /home/user/wt/bench.lock taskset -c 3 ...`, one process, seed 0, manifest `/home/user/wt/manifest.json` (all 37 dev30 IDs; puzzles sha b0c70d84..., v18 sha 9df5e8b6..., dev30 sha 9807ee7a...; 4 vCPU shared container). Memory was measured in a separate tracemalloc run (it inflates CPU, so it is not used for timing).
Commits (all pushed): 455953e (tiny, fixture, tests; its trailer used the brief's co-author line, the later ones use the session-reminder line), e9d1b27 (real generator and driver), plus the final results commit.
Fixture file: `/home/user/wt/exchange/u1_families_v1.jsonl`, 5,179 rows (1 share-7 + 5,040 tiny + 138 real), all validated by key check and replay, sha256 480a9e34f7cfc56ecd603d6a3f504dc81a03bdff3f51a81d77f2f57f0dd6b203. Ids: `tiny-S<pool>-<x>-<y>-<policy><K>` (shortest8, helper8, helper_div8, helper_div4, full = complete families), `real-start-<id>-<x>-<y>-...`, `real-cut-<id>-<x>-<y>-...` (helper_div16 and shortest4). T = D = the pair; witnesses end in the goal, trimmed to its ancestors, no duplicate writes.

## 2. Correctness (independent references)

- Own bitmask forward BFS (does not use `arithmetic.py`, does not copy the PR reproducer). `_make_reach` checked against `arithmetic.enumerate_recipes` on 200 random sets.
- Reconciliation, 1,008 cases (6 pools x 168 disjoint pairs), no mismatch: shortest writes +0/+1/+2 = 915 / 1,007 / 1,008; fewest helpers outside T +0/+1 = 1,000 / 1,008. Histograms: write slack {0:915, 1:92, 2:1}, helper slack {0:1000, 1:8}. Complete families recover the optimum in 1,008/1,008.
- Joint optimum of every pair checked against a second BFS using the repository's recipe index on all six pools (test `test_joint_opt_against_repo_bfs`): identical.
- The real generator `gen_plans` (repository arithmetic, inverse last-helper search) reproduces the bitmask families exactly (same plan sets) for goals of pools {7}, {2,3}, {4} (test).
- Frozen regression S={7}, T={11,15}: joint optimum 5; local optima 4 (11) and 3 (15); with one extra write per goal the best union is 6, with two extra it is 5 (this is the single slack-2 case). The fixture example replays and is accepted by the validator. Recipe order conversion (`to_recipes`) is tested with `replay_recipes`.
- Exact `helper_pulse.decide` was used as a reference on real cuts (section 4); it never contradicted a generated union (0 discrepancies). No correctness discrepancy found.

## 3. Tiny coverage experiment (limit 20, 1,008 cases, complete candidate generation)

Hits of the capped retained lists, K plans per goal, exhaustive cross-product scoring, deterministic ties (shortest: writes, mask; helper: writes outside T, writes, mask; helper_div: same, then within an exact tie group greedily most new intermediates, then mask):

| policy | K=4 hit (excess) | K=8 hit (excess) | K=16 hit (excess) | smallest K that always works |
|---|---|---|---|---|
| shortest-first | 868 (151) | 955 (55) | 990 (18) | 32 |
| helper-first | 974 (35) | 1,005 (3) | 1,008 (0) | 12 |
| helper-first + distinct intermediates | 985 (23) | 1,006 (2) | 1,008 (0) | 9 |

Excess = total extra writes over the joint optimum summed over cases. Smallest-K histogram (cases needing K <=1/2/4/8/16/>16): shortest 464/230/174/87/35/18; helper 643/224/107/31/3/0; helper_div 643/216/126/21/2/0.
Generated list (complete families, up to 178 minimal plans per goal, 3,564 in total over six pools) always recovers 1,008/1,008.

Where coverage is lost: the 53 shortest-first misses at K=8 all have local slack 0 or 1, but 30 of them have slack 0 on both cost models, i.e. the optimal union uses plans that are locally cheapest, and they are dropped by tie order among many equally cheap plans, not by the cost ranking. Helper-first removes most of this (helper cost slack is 0 in 1,000 cases) and the remaining 2-3 K=8 misses all have helper slack 0 as well: they are pure ties. Misses by pool at K=8: shortest {2}:17, {4}:9, {3}:8, {7}:8, {2,3}:7, {5}:4; helper_div only pool {4} (2).
Worst counterexamples at K=8: shortest S={2}, x,y=13,14 optimum 5, union 7 at K=4/8, 6 at K=16, needs K=25; helper S={3}, 11,13 optimum 5, union 6 until K=9; helper_div S={4}, 11,13 optimum 5, union 6 until K=9.
CPU (core 3, no tracemalloc, whole run 0.87 s CPU / 0.88 s wall): generation 0.078 s for all six pools; retention+scoring shortest 0.0074-0.0081 s, helper 0.012-0.013 s, helper_div 0.023/0.031/0.052 s for K=4/8/16 (the diversity greedy costs about 4x more than helper-first). Peak list size per goal = K (by construction; complete families up to 178). Memory: tracemalloc peak 1.97 MB, maxrss ~20-23 MB.
Caveat: these are hindsight counts on a 20-value toy; only the structure (ties, not slack, are where shortlists lose) carries over, not the numbers.

## 4. Real instances (dev30, all 37 IDs, 1 worker, 2 CPU-s per arm per ID incl. generation, indexing, scoring, v18 validity check)

All 37 v18 programs pass `check_program` (37/37 valid, none missing). Generation is bounded: forward layers of feasible helper sets, last-helper by `one_step_inverse`, deterministic node cap (visited nodes counted, never wall clock). A plan list is complete for h helpers only if all layers < h were visited; otherwise "capped".

**Arm A, S = puzzle starting values (the plain reading).** Per ID 3 smallest-target pairs plus 3 pairs sampled with Random("0:id:start"); `--hmax 4 --node-cap 3000`. Denominator 222 pairs: 216 `no_plans` (no goal plan within 4 helpers from the starts, 144 goal searches complete, 300 capped at 3 helpers), 6 ok, all on scored_0061 (4 targets). Control union 16 vs generated 14 on those 6; retained lists recover the generated value at every K and policy. Generation consumes the budget: CPU 35.4 s total, 4 IDs overran 2 s (scored_0912 2.39, scored_0968 2.37, scored_0357 2.22, scored_0255 2.04). Conclusion: from the starts alone, 17-60 bit targets are far outside bounded single-target generation; this arm is a negative result and says nothing about overlap.

**Arm B (labelled; not the plain reading), incumbent cut.** For a target pair (x,y) of the v18 DAG, R = the private cone (every non-goal member's consumers lie in R, no other target removed), S = starts plus the operands of R outside R, so the incumbent's own |R| derivation is feasible from S and acyclic. Pairs with 4 <= |R| <= 8, 4 sampled per ID with Random("0:id:boundary") (142 pairs sampled, fewer than 4 per ID where the ID has fewer candidate cones), `--hmax 3 --node-cap 1500`.
- 63 pairs ok (|R|=4: 43, 5: 12, 6: 8), 79 `no_plans` (a goal has no plan within 3 helpers in the capped search: all |R| 7-8, most |R|=6). Generation: 282 goal searches capped at 2 complete helper layers, 2 complete at 3. CPU 37.5 s total (max 2.05 s, scored_0912 and scored_0992 overran 2 s); the exact reference cost another 41.9 s and is not charged.
- On the 63 ok pairs: sum of control (shortest single plan per goal) 283, generated lists 280, retained K=4/8: 281, K=16: 280 (all three policies identical). Pairs where a retained or generated list beats the control: 2 (scored_0021 [492895,517234]: control 6, generated 4, K=4/8 gives 5 for all policies, K=16 gives 4; scored_0461 [47592,6519145]: control 5, 4 at every K). Policies are indistinguishable here.
- Generated union equals the incumbent |R| on all 63 (0 below, 0 above). The exact `decide` reference (not charged) is feasible on 59 pairs with writes = |R| in all of them, so no cut was improvable; 83 references are unknown (node cap 30,000) with helper lower bounds 3-4, consistent with |R| 6-8. No generated union is below the exact reference (0 discrepancies).
- Result: useful overlap relative to a single-plan control exists on 2/63 pairs, but never beats the verified incumbent's own cone, so there is nothing to splice.

## 5. Result categories (kept separate)

1. Verified solution quality: none. No program was spliced, no union below the incumbent was found, marginal savings over v18: 0 claimed. v18 verified 37/37 as the baseline.
2. Exact proof capability: none claimed. Capped generation never certifies a miss; all `capped` rows are "unknown". The only exact statements are the tiny (complete) results and the reference `decide` statuses reported above, which come from existing code.
3. Computational efficiency: tiny generation + scoring 0.87 s CPU for 1,008 cases; real generation 35-38 CPU s per arm over 37 IDs, with 6 ID-level 2 s overruns and no CPU saving to compare, since no arm produced a shorter program.
4. Negative results and likely explanations: (a) From the starts, targets are 17-60 bits, generation within 4 helpers finds nothing (216/222 empty): the useful derivations are many writes deep. (b) On incumbent cuts, 79/142 pairs are empty because a goal needs more than 3 helpers, so the interesting (larger) cones are exactly where bounded generation fails. (c) Where lists exist (|R| 4-5), v18 already contains the best plan and the exact reference confirms it, which is the expected outcome of earlier LNS and window repair. (d) helper-first and diversity give no measurable edge on real cuts (identical sums); their advantage appears only in the toy.
5. Recommended next steps: defer expansion of the list-based approach (plan rule: no gain over shortest-first, generation consumes the budget). If revisited, generate against U4 repair cuts with larger helper bounds, using helper-first tie breaking and K=16, and spend effort on cuts with |R| >= 6; consume `u1_families_v1.jsonl` in U2 to see whether exact selection changes the two overlap cases. Do not use diversity (4x retention CPU, no real gain).

## 6. Decision

Defer. Tiny result is reproduced exactly and explains where shortlists lose (ties among locally cheapest plans; K=16 helper-first is lossless there), but on real cuts the overlap that survives (2/63) never beats the incumbent and generation on the starts consumes the 2 s budget with no lists.
