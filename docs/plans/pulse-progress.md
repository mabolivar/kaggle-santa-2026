# Pulse plan — implementation progress

Plan: [2026-12-16-2013-feat-santa-pulse-plan.md](2026-12-16-2013-feat-santa-pulse-plan.md).
Branch `docs/pulse-helper-enumeration`. All numbers below were produced on this branch; programs
are replayed with `santa.verify.check_program` before any length is reported.

**Deviation from the plan:** the plan routes evaluation results to `report/dev_subset.md`. This
work keeps its evaluation log here instead (independent take; `report/` is not touched).

## Status by unit

| Unit | Status | Files |
|---|---|---|
| U1 arithmetic + references | done, tests pass | `src/santa/arithmetic.py`, `src/santa/pulse_types.py`, `tests/pulse_reference.py`, `tests/test_pulse_u1.py` |
| U2 helper decision oracle | done, tests pass | `src/santa/helper_pulse.py`, `tests/test_pulse_u2.py` |
| U3 fixed-window repair | implemented, tests pass; gate result below | `src/santa/pulse_repair.py`, `tests/test_pulse_u3.py` |
| U5a benchmark driver | pending | |
| U4 shared-helper construction | pending | |
| U6 / U7 / U8 | pending / gated | |

## Milestone 1 — U1/U2/U3 correctness (2026-12-17)

`PYTHONPATH=src python -m unittest discover -s tests -p 'test_pulse_u*.py'`: 26 tests, OK, 2.5 s.

- Generator vs independent ordered-pair interpreter (limits 10 .. 10^18, equal operands, inexact
  division, products at the limit, no zero): agree. Incremental `extend` == rebuild on 80 random
  update chains. Inverse candidate set complete for direct hits (200 random cases, exhaustive h).
- **Appendix A reproduced:** 5,430 cases, helper histogram {0: 1962, 1: 2730, 2: 715, 3: 23},
  274,479 plain vs 17,711 closed states, contracted and plain optimum agree; `decide()` returns
  the same optimum, a replayable witness of length n + h, on all 5,430.
- Fixtures F1, F2, F3 (budget 1 infeasible, 2 feasible, 4 writes), F4 (cache identity: free
  {4,8} -> 0 helpers, free {8} -> 1), F5, F8 (relaxed part), F9, F10: pass.
- 400 random relaxed queries (free != goals) vs BFS reference at budgets <= 3: identical optimum.
  Forced interruptions (1..40 nodes): never a false infeasible, helper_lb never above the truth.
- U3: F6 (bound 3 = B 2 + h 1), F7 (length 1 proved), V2 on 400 random tiny machines
  (2-3 registers): 360 windows checked, B + h <= physical BFS optimum on every one, all 125
  "proved" windows equal the BFS optimum, 224 verified improvements replay.

Removed during review: a `start_budget` option of `decide` that credited unproved exclusions.

### U3 design note — exit contract
The suffix is kept up to a consistent register renaming (a permutation of all register fields of
the suffix), so the exit contract is the multiset of suffix live-in values, not fixed slots. This
is a weaker contract than fixed slots, so the bound B + h is still valid for the plan's fixed-slot
contract and "proved" windows are proved for both. The V2 reference uses the renaming goal.

## Milestone 2 — U5 gate: window slack on real programs

Slack of a contiguous window = w - B (writes that are neither obligations nor exit values).
Improvement requires the relaxed oracle to succeed with k = slack - 1 helpers.
dev30 (37 puzzles), all offsets of v18:

| w | slack 0 | 1 | 2 | 3 | 4 | 5 | 6+ |
|---|---|---|---|---|---|---|---|
| 6 | 1121 | 1424 | 1671 | 1199 | 343 | 15 | 0 |
| 10 | 459 | 616 | 776 | 1047 | 1131 | 939 | 661 |
| 16 | 155 | 221 | 309 | 352 | 476 | 601 | 3299 |

Many windows sit at k = 0..2, the regime where the oracle is complete and cheap, so per the plan
U3 was run before U4.

### Window repair on v18 (windows 2..24, k <= 2, 0.5 s per window)

| puzzle | v18 | after | windows tried | proved optimal (k=0 / 1 / 2) | k=2 unknown | time |
|---|---|---|---|---|---|---|
| scored_0021 | 39 | 39 | 227 | 105 / 64 / 58 | 0 | 0.6 s |
| scored_0276 | 77 | 77 | 565 | 215 / 155 / 195 | 0 | 14.2 s |
| scored_0968 | 179 | 179 | 1061 | 450 / 462 / 89 | 60 | 60 s |

Every completed window decision on v18 is a proof that the window is optimal given its prefix
registers and suffix (renaming contract). No schedule or replay failures. Cost: k=0 and k=1 are
~1 ms per window; k=2 costs 0.07-0.4 s per window in pure Python with ~48 pool values.

**Positive control** (unpolished `data/sample_submission.csv`, 10 s/puzzle): 306 -> 240,
614 -> 598, 1637 -> 1635, 1678 -> 1677 (85 instructions, every program verified), so the
feasible path (oracle witness -> schedule -> suffix renaming -> replay) works.

**Reading.** v18 is already window-optimal for contiguous windows at k <= 2. Contiguous U3 is kept
as a proof/correctness tool (it certifies local optimality), not as a score method on v18.
