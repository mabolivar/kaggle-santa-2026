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
| U3 fixed-window repair | done, tests pass; no savings on v18 (kept as proof tool, opt-in) | `src/santa/pulse_repair.py`, `scripts/improve.py` (`--method pulse/pulse_hybrid`), `tests/test_pulse_u3.py` |
| U3+ DAG-neighbourhood regrowth (addition, plan U3 exit clause) | done, tests pass; no savings on v18 | `src/santa/pulse_dag.py` |
| U5a/U5b driver + evaluation | done; log kept in this file | `scripts/bench_pulse.py`, `tests/test_pulse_u5.py` |
| Certification (R2) | done (see Milestone 6) | `scripts/pulse_prove.py` |
| U4 shared-helper construction | descoped at the gate (evidence in Milestone 4) | |
| U6 CP-SAT arithmetic DAG | fixtures only (gate failed) | `src/santa/arithmetic_dag.py`, `requirements-pulse-dag.txt`, `tests/test_pulse_u6.py` |
| U7 helper bounds | implemented, ablation negative, disabled | `src/santa/pulse_bounds.py`, `tests/test_pulse_u7.py` |
| U8 parallel Pulse | descoped (arithmetic below) | |

Implementation note: the environment offered no in-process sub-agent tool, so all units were
implemented and reviewed directly by the orchestrator, one unit at a time, at most two processes.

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

## Milestone 3 — dev30 screen (V3), all arms at 2 s/puzzle, seed 1, 1 worker

`bench_pulse.py --set subsets/dev30.csv --arms baseline lns pulse pulse_hybrid dag dag_hybrid
--seconds 2` (run 20261217T024013-8c530fdb6a, sha a4edeef). Weighted = dev30 weights x length,
i.e. the full-set estimate. Every row verified, 0 errors, 0 fallbacks.

| arm | raw (37) | weighted est. | saved (weighted) | W/T/L |
|---|---|---|---|---|
| baseline v18 | 5957 | 152,146 | 0 | 0/37/0 |
| lns 2 s | 5956 | 152,128 | 18 | 1/36/0 |
| pulse (window repair) 2 s | 5957 | 152,146 | 0 | 0/37/0 |
| pulse_hybrid (1 s LNS + 1 s repair) | 5954 | 152,085 | 61 | 3/34/0 |
| dag 2 s | 5957 | 152,146 | 0 | 0/37/0 |
| dag_hybrid (1 s LNS + 1 s DAG) | 5956 | 152,128 | 18 | 1/36/0 |

Attribution from the JSONL stats: **all** hybrid wins come from the LNS half (`lns gains = 1`,
repair/DAG stage 0); LNS is stochastic and a 1 s run happens to hit different single wins than
a 2 s run. Marginal verified savings of the Pulse stages on v18: **0**. No arm meets the plan's
promotion rule (reproducible verified wins), so no dev80 confirmation was run.

DAG-neighbourhood arm (cut seeds + private cones, joint regrowth of all obligations from every
non-descendant value, squeeze + replay): on v18 every k <= 1 neighbourhood sampled was proved
locally optimal (e.g. scored_0968: 516 proved, 0 accepted). k = 2 with the complete oracle on a
~180-value pool costs 3-5 s per decision in Python (20/32 hit a 5 s cap), all completed ones
proved. Positive control on the unpolished sample submission: 306 -> 79, 614 -> 512,
1637 -> 1421 (verified).

## Milestone 4 — U4 gate: descoped, with evidence

1. **The union-cost look-ahead U4 describes already exists** (`split_beam_la.py`: candidate
   plans re-priced against the other remaining targets).
2. **Target structure is real but already exploited.** Integer-multiple relations
   b = c*a + e (c <= 64, |e| < sqrt a) between targets of one puzzle, dev80, vs a null of
   cross-puzzle pairs with matched bit length:

   | class | pairs | rate | null rate | already used by v18 (a ancestor of b) |
   |---|---|---|---|---|
   | independent | 11,104 | 0.02% | 0.00% | 1/2 |
   | mixed | 7,590 | 0.70% | 0.00% | 51% |
   | multiplicative | 4,232 | 2.10% | 0.10% | 39% |
   | shared | 10,266 | 2.65% | 0.01% | 50% |

   `split_beam.expand` already prices products A*B with A from the pool and B near r/A, i.e. the
   route b = c*a + e once a is built, so relation-driven helpers are inside the existing
   constructor; the DAG oracle (Milestone 3) finds no cheaper regrowth of v18 cones at k <= 2.
3. **The bar is high.** split_beam (K = 128/96) + 30 s LNS on 9 class-stratified dev30 puzzles:
   582 raw -> 507 after LNS vs v18 496 (+2.2%, never below v18 on any puzzle). A constructor
   variant would need > 2% better post-LNS lengths at matched CPU to change a portfolio minimum.
   Given 1 and 2, a new shared-helper constructor was not built.

## Milestone 5 — U6, U7, U8 gates

**U6 (CP-SAT, optional dependency).** Complete-envelope and restricted modes implemented with
the plan's caps (250 values, 10k recipes, one thread); agrees with U2 on F1-F4, F8 (restricted
failure, rank constraints reject the 4 <-> 8 cycle), a mutual-dependency case, and 180 random
decisions. Throughput on 100 small budget-2 queries: U2 20,364 vs U6 41 decisions/CPU-s with
identical answers. Restricted-mode headroom on v18 (dev30): only 321 of 5,957 values have an
alternative *acyclic* producer inside v18's own value set, and **0** single-use helpers can be
dropped by switching their user's producer. Stopped at fixtures, per the gate.

**U7 (bounds).** Layers (exact, capped at 60k pair evaluations per layer) and pair-subset (exact
U2 subqueries, budgets <= 2, cached) callbacks; admissible on every reachable closed state of
60 random small queries (vs BFS), and `decide` returns identical answers with each callback on
150 queries. Ablation on dev30 whole-puzzle certification at 3 s/puzzle:

| callback | sum of exhausted helper budgets (37 puzzles) | search nodes |
|---|---|---|
| none | 127 | 21,066 |
| layers | 120 | 9,951 |
| subsets | 127 | 26,608 |
| both | 120 | 9,091 |

Layers halves the node count but costs more than it saves; subsets adds nothing. Both disabled.

**U8 (parallel).** Descoped. Each extra helper level multiplies the search by |F(A)| (hundreds
at the puzzle root, thousands in windows); two workers give at most 2x nodes, which buys no
additional budget level. Throughput parallelism across puzzles (already in the drivers) is the
better use of the two allowed processes.

**Real-scale cross-check of the oracle.** Besides the synthetic tests, `decide` was compared
with the independent BFS on real puzzles (starts from scored puzzles, goals drawn from early
v18 DAG values of 40-60 bits plus real targets as free values): 24 cases at budget <= 3 and 18
at budget <= 4, optima 1-4 helpers and exclusions, **0 mismatches**. A data-gated version is in
`tests/test_pulse_u2.py`.
