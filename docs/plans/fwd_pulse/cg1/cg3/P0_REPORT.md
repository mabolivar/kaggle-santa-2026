# CG-3 P0: pool reconstruction. Result: a RECONSTRUCTION, identity not verified, stopped before P1

Owner approval: 7877679389. One execution, 1 core, cap 900 CPU-s. Inputs: the archived 113 control (blob 2cd5d167…) and practice_0030 only. No reference data, no B recipes, no other IDs, no scored data.

## What ran

- `scripts/cg3_p0.py` (commit f35fc22) ran the frozen code: `cg2_colgen.py` and `cg2_owner.py` match bb13609 (checked with `git diff --quiet`), the code of the original run.
- Rounds 1–19 used the same inputs, order, LP solves (HiGHS) and cut loop.
- The periodic integer masters were stubbed out. In `cg2_colgen.run` they only set `hint` and `best_*`, never the LP, cuts or pricing.
- `RESERVE` only decides when the loop exits. In the original run, rounds 1–19 never reached the reserve check: round 19 ended at 866 CPU-s, against a threshold of 1,000.
- The run stopped right after the round-19 record, which is logged after that round's additions. The original final master solved exactly that pool, because round 20 stopped at the reserve before pricing.
- CPU: **707.39 s** (self plus children, via `getrusage`). The run ended at 00:54 UTC. No process remains.

## Result

- **Recipes: 1,074.** Canonical form: sorted `[v, op, a, b]`, compact JSON, in `pool_round19.json`.
  - Pool SHA-256 (canonical string): `06470472…8931`.
  - File SHA-256: `1068ea64…aa4`.
- **All 19 rounds match the original record** (`cg2_run/stage_CG.jsonl`, SHA-256 b7480047…) on every logged field: LP value, cuts, converged flag, pool size, negative and added counts, best reduced cost, top-3 bundles (rc, hub, consumer count) and fractional-operand counts. No mismatches (`p0_rounds.jsonl`, SHA-256 898827a4…).

## Identity

- **What the contemporaneous evidence covers:** per-round aggregates, plus the hub and consumer count of the top 3 bundles in each round.
- **What it lacks:** no original pool digest and no recipe-level listing. The final-master entry records only status and model.
- **What the trajectory match shows:** the LP objective at each round depends on the whole pool and cut set, so 19 exact matches are strong evidence that the rebuild followed the same trajectory.
- **Why that is not enough:** it does not cover each of the 1,074 recipes. Under owner rule 1, the result is labelled a **reconstruction**, and **P1 was not started**.

## Missing evidence that would have verified identity

A SHA-256 of the canonical pool, or the recipe list, written by the original run at the end of round 19. Without that, identity can only be inferred from the trajectory match, not verified.

## Decision needed (owner)

Does the exact 19-round trajectory match count as sufficient equivalent evidence for P1 on this reconstructed pool? If it doesn't, CG-3 ends here.

## Closure (owner 7877720952)

The identity gate stays closed. CG-3 is closed as a **reconstruction only**. P1 is not run. Whether the original pool contains a replayable program of 112 writes or fewer remains open. The reconstructed pool is kept, separately identified by its own SHA-256, `06470472…8931`, for any future use.
