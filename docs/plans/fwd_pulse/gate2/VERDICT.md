# Gate 2 verdict: forward Pulse fails as a standalone solver

- **Run:** 12 practice parents × 3 arms × 300 s CPU, on frozen fb9a10e (U8 engine), with 3 workers.
  - Total 10,570 CPU-s (2.94 CPU-h, under the 3.0 CPU-h ceiling).
  - 0 failures, 0 incomplete, 0 cap violations.
- **Replay:** every one of the 36 programs was replayed independently with `check_program` against `data/practice_puzzles.csv`: 0 mismatches.
- **Pass rule** (P's total replayed writes ≤ B's at both 30 s and 300 s): **FAIL**.

| Arm | Total writes at 30 s | Total writes at 300 s |
|---|---|---|
| P, forward Pulse | 603 | 587 |
| B, beam | 545 | 532 |
| B+L, beam + value LNS (beam 30 s, then LNS) | 545 | **457** |

- **P against B:** 0 wins, 0 ties and 12 losses at both checkpoints. P against B+L: 12 losses at 300 s.
- **Proofs:** 0 of 12. P's lower bounds total 193, against 457 for the best programs. Per parent, L exceeds the number of targets by 3–6.
- **Where P's CPU went:**
  - All 4,541–7,234 `decide` calls per parent were interrupted (0 feasible).
  - Every incumbent came from greedy completion (1–4 per parent); none came from `decide` or from the queue reaching a goal.
  - Forced target writes fired on only 3 parents.
  - No parent hit the queue cap (12,573–456,953 pushes).

| Parent | P (Pulse) | L | B (beam) | B+L |
|---|---|---|---|---|
| practice_0006 | 31 | 14 | 27 | 21 |
| practice_0024 | 30 | 17 | 28 | 25 |
| practice_0114 | 52 | 18 | 48 | 38 |
| practice_0116 | 73 | 15 | 65 | 56 |
| practice_0118 | 40 | 14 | 35 | 29 |
| practice_0136 | 53 | 19 | 47 | 40 |
| practice_0146 | 40 | 13 | 37 | 33 |
| practice_0159 | 29 | 12 | 27 | 24 |
| practice_0166 | 45 | 17 | 41 | 31 |
| practice_0170 | 30 | 17 | 28 | 23 |
| practice_0186 | 125 | 19 | 113 | 107 |
| practice_0198 | 39 | 18 | 36 | 30 |

## What it means
- **As a whole-puzzle solver, cold forward Pulse is not competitive.** Its programs are 10% longer than beam's and 28% longer than B+L's at the same CPU. Its proofs and bounds do not reach whole puzzles.
- **The gaps are large.** On these parents, U − L ranges from 12 to 88 writes even for the best arm. The exact `decide` sub-search never completes at whole-puzzle scale with a 2,000-node limit.
- **Pulse remains useful where gate 1 showed it works:** small residual states, where h ≤ 3 helper values are still needed. So its future roles are:
  - a warm start from a beam + LNS program (U10);
  - proofs and labels on short suffixes (DAgger);
  - and not a standalone solver.
- **For the DAgger plan (#11):** Pulse's anytime labels at depth are worse than beam + LNS. Labels for states far from the end should come from the B+L program (the best known program from that state), not from capped Pulse. Exact Pulse labels stay for states with h ≤ 3.
- **Owner's Anytime Pulse plan** (comment 7844216570, warm start from saved programs): this result favours it over cold Pulse.
