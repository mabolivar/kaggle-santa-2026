# CG-3 proposal: warm-started, diving branch-and-price on practice_0030 (not approved; nothing run)

The user asked for this proposal on 2026-12-20. It follows the CG-2 closure (owner 7876636501). No compute starts until the owner or the user approves.

## Why

- **The integer search stalls.** The dual-priced CG lowered the LP from 113 to 76.7, and by round 19 pricing was nearly exhausted (one negative bundle). Integer recovery stayed at 113.
- **The final pool was never resolved.** On the 1,074-recipe pool, CP-SAT stopped at 113 with bound 87 after 90 s.
- **The LP drop is fractional.** It comes from fractional hub sharing and fractional cycles, so root duals reward columns that only help the fractional LP.
- **Branch-and-price fixes the steering.** It prices again after each integer decision, so the duals reflect committed choices. Run as a dive, it is a primal heuristic. No optimality claim: pricing is heuristic, and the root gap is about 32%.

## Starting from all generated columns (user question)

- **What was saved.** The pools were not stored. The logs keep only counts and hashes (`cg2_run/stage_B.jsonl`, `stage_CG.jsonl`).
- **What can be rebuilt.** The CG pool sequence is deterministic in the round number: HiGHS LP, sorted candidate iteration, and pricing that never reads the integer master. Rerunning the same code for 19 rounds without the periodic masters rebuilds the 1,074-recipe pool. That is a rerun, which the CG-2 closure forbids without approval.
- **What the warm start includes.** All columns are dumped to `cg3/pool_round19.json` with a SHA-256. The 327 rewired recipes from B are added, since they are control-derived. B's 3,150 hubs are not added: they were dominated by circular inverses and cannot be rebuilt cheaply apart from B's master calls.
- **Effect.** Starting from all generated columns skips about 870 CPU-s of re-pricing in later phases and gives every phase the same reproducible starting pool.

## Phases (each needs approval; 1 core each, single-thread, control only, no reference data)

| phase | what | cap (CPU-s) | stop / gate |
|---|---|---|---|
| P0 | Rebuild and dump the round-19 pool (no masters); check that the count is 1,074 | 900 | count mismatch → stop |
| P1 | Long CP-SAT integer master on the P0 pool plus the 327 rewired recipes; hinted with control | 600 | ≤ 112 replayed → report; else report final bound (settles whether the pool holds 112) |
| P2 | Strengthen the root: level (MTZ) variables in the LP, cuts run to convergence (cut-entering lists cached), re-price from the P0 pool | 600 | report the new LP bound and new columns |
| P3 | Diving branch-and-price: fix the most-integral fractional y_v to 1 (then y ≈ 0 to 0); converge LP, cuts and pricing at each node; CP-SAT and realise at each depth-5 node; limited backtracking (discrepancy ≤ 2) | 1,200 | ≤ 112 replayed in 48 registers; stop at ≤ 111 or cap |

- **Total requested:** ≤ 3,300 CPU-s across the four phases, on at most two cores at once (P1 and P2 can run in parallel after P0).
- **Integrity:**
  - control only, from archive blob 2cd5d167…;
  - deterministic seeds;
  - pool and output hashes logged;
  - no reference program, recipes or rankings;
  - no other IDs and no scored access.
- **What to report:** model versus physical length, LP bounds, nodes, CPU per phase, and unresolved searches. If P3 passes, a matched multi-ID screen needs separate approval.

## Questions for the owner

1. Approve P0–P3 as listed, or a subset (P0 + P1 alone answers "was 112 already in the pool?").
2. Confirm that adding B's 327 rewired recipes is allowed; they are control-derived.
