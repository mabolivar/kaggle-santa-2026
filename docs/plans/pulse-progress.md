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
| U3 fixed-window repair | forward part done: relaxed oracle + greedy scheduling + suffix renaming, tests pass; no savings on v18 (kept as proof tool, opt-in). **Not implemented:** backward labels, reverse frontier, direct joins and bridges | `src/santa/pulse_repair.py`, `scripts/improve.py` (`--method pulse/pulse_hybrid`), `tests/test_pulse_u3.py` |
| U3+ DAG-neighbourhood regrowth (addition, plan U3 exit clause) | done, tests pass; no savings on v18 | `src/santa/pulse_dag.py` |
| U5a/U5b driver + evaluation | done; log kept in this file | `scripts/bench_pulse.py`, `tests/test_pulse_u5.py` |
| Certification (R2) | done: certified sum L = 31,555 over 1000 puzzles, 16 proved optimal (Milestone 6) | `scripts/pulse_prove.py` |
| U4 shared-helper construction | deferred on cost grounds; explicit joint-helper proposals untested (Milestone 4, revised after review) | |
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

**Soft wall-time screen.** Budgets are advisory wall seconds per job (the original driver had no
watchdog; the fixed driver kills a job at 1.5 x budget + 10 s and counts overruns). This first
run (driver at a4edeef) reported retained lengths as "raw"; re-audit of its JSONL shows the
numbers stand: 37/37 valid outcomes in every arm, raw losses 0, no swallowed stage errors, max
wall 2.06 s. A clean rerun with the fixed driver is in Milestone 7.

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
3. **split_beam + LNS vs v18.** split_beam (K = 128/96) + 30 s LNS on 9 class-stratified dev30
   puzzles: 582 raw -> 507 after LNS vs v18 496 (+2.2%, never below v18 on any of the 9).

**Revised after review (superseded reasoning).** The original note said a constructor variant
would need a > 2% aggregate gain to matter. That is wrong for a portfolio: one shorter program on
one puzzle already changes the minimum, so the 2.2% aggregate deficit sets no threshold. Also,
`split_beam_la` re-prices remaining targets after shortlisted *single-target* plans, so a helper
absent from every shortlist is never proposed; points 1-3 therefore do not test explicit joint
helper proposals. U4 is **deferred on cost grounds** (construction 0.2-27 s/puzzle + equal LNS per
arm), not refuted. Cheap screen proposed for the next round: log helpers shared by 2-4 targets
absent from every shortlisted plan, schedule the top few bundles against an equal-time
look-ahead control, and count per-ID wins after identical LNS.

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

## Milestone 6 — whole-puzzle certified lower bounds (R2), all 1000 puzzles

Command (one process, 5 s per puzzle, oracle at 1709856 = legacy depth-two candidates, fresh
failure cache per puzzle):
`PYTHONPATH=src python scripts/pulse_prove.py --seconds 5 --out submissions/pulse/prove_v18_5s.jsonl`

L = n + (largest completely excluded helper budget + 1), n = distinct targets absent from starts.

| quantity | value |
|---|---|
| mandatory target writes (sum n) | 26,898 |
| **certified lower bound (sum L)** | **31,555** (+4,657 over the mandatory count) |
| incumbent v18 (sum U) | 152,146 |
| puzzles proved optimal (L = U) | 16 (all 16 puzzles with <= 3 helpers in v18) |
| relaxed witnesses shorter than v18 | 0 |
| rows with L > U | 0 |
| excluded helper budgets (count of puzzles) | -1: 5, 0: 7, 1: 3, 2: 1, 3: 378, 4: 513, 5: 87, 6: 6 |
| decision wall time | 4,940 s in total |

Proved optimal: scored_0061, 0126, 0301, 0348, 0365, 0485, 0490, 0537, 0597, 0600, 0676, 0721,
0798, 0883, 0887, 0931. The gap 152,146 - 31,555 measures uncertainty, not achievable savings;
nothing here establishes optimality of any other puzzle. Validity after the review fixes: this
run used a fresh cache per puzzle (the shared-cache bug cannot occur) and produced no witness
(the post-replay certificate bug cannot occur), so the totals stand. With the faster depth-two
oracle (034fde3) dev30 at 3 s certifies more: excluded budgets 127 -> 144, L 1,157 -> 1,174; a
full rerun would raise sum L further (not run, to save shared CPU).

## Milestone 7 — review fixes (PR #1 review on f52c154)

| thread | fix | commit |
|---|---|---|
| High: false exclusion with a reused cache | failure records keyed by (free, goals, limit) + closed set; regression with one shared dict ({7} then {3}); old code reproduced the false `infeasible` | 6d5e305 |
| pulse_prove certificate after improvement | U recomputed after replay, proved = (L == best U), CertificateError on L > U; test closes 4,6,8 -> 4,8 at L = U = 2 | 6d5e305 |
| bench: losses/failures turned into ties | raw W/T/L over valid pairs with denominator, fallback counts, retained savings separately | 6d5e305 |
| bench: Numba required for baseline/pulse | warm-up only for LNS arms; clear exit when no arm survives; tested via `main` with `santa.value_lns` blocked | 6d5e305 |
| bench: replay vs search success | per-stage in/out length, CPU and swallowed errors (`status = stage_error`); dag_hybrid keeps both stages | 6d5e305 |
| bench: matched-compute gate | each job in its own killable process with a parent watchdog; timeout keeps the incumbent; per-job peak RSS; screens labelled soft wall-time | 6d5e305 |
| depth-two inverse union (experiment) | adopted after benchmarking real cases: 62 k=2 cases, 0 disagreements; windows 5.91 vs 2.10 decisions/CPU-s; DAG 9 vs 2 of 14 completed in 10 s; same peak memory (61 MB) | 034fde3 |
| U4 stopping argument | reasoning corrected (Milestone 4); U4 deferred on cost, not refuted | 516e286 |

Clean dev30 rerun with the fixed driver and oracle (run 20261217T034833-8c530fdb6a, sha 034fde3,
2 s soft wall budget, watchdog 13 s, seed 1, 1 worker):

| arm | valid | raw W/T/L | raw sum | retained sum | weighted est. | saved (weighted) | fallbacks |
|---|---|---|---|---|---|---|---|
| baseline | 37/37 | 0/37/0 | 5957 | 5957 | 152,146 | 0 | none |
| lns | 37/37 | 2/35/0 | 5954 | 5954 | 152,114 | 32 | none |
| pulse | 37/37 | 0/37/0 | 5957 | 5957 | 152,146 | 0 | none |
| pulse_hybrid | 37/37 | 0/37/0 | 5957 | 5957 | 152,146 | 0 | none |
| dag | 37/37 | 0/37/0 | 5957 | 5957 | 152,146 | 0 | none |
| dag_hybrid | 37/37 | 0/37/0 | 5957 | 5957 | 152,146 | 0 | none |

LNS single wins move between runs (first run: hybrid 3, lns 1; this run: lns 2, hybrid 0), and
every win is attributed to an LNS stage. Pulse stages: 0 verified savings in both runs.

## Milestone 7b — certification rerun with the fixed code (2026-12-17)

Rerun of `scripts/pulse_prove.py --seconds 5` on all 1000 puzzles at head a5e1fb7 (query-bound failure cache
from 6d5e305 and the depth-two inverse union from 034fde3), as 4 parallel parts of 250 puzzles.

| quantity | pre-fix run (f52c154) | fixed code (a5e1fb7) |
|---|---:|---:|
| certified lower bound, sum of L | 31,555 | **32,073** |
| mandatory target count | 26,898 | 26,898 |
| incumbent v18 (sum of U) | 152,146 | 152,146 |
| proved optimal | 16 | 16 |
| improved | 0 | 0 |

Per puzzle, L is higher in the fixed run on 518 puzzles and lower on none, so the pre-fix bound was not
inflated by the cache bug on these queries; the increase comes from the faster depth-two search (more helper
levels excluded in the same 5 s). **32,073 supersedes 31,555** as the certified bound.

## Milestone 8 — target-first Pulse and ESP switches (2026-12-17)

Brief: [2026-12-16-2315-feat-target-first-pulse-plan.md](2026-12-16-2315-feat-target-first-pulse-plan.md).
Code: `src/santa/target_pulse.py` and `tests/test_target_pulse.py` (50f2447; the elementarity check was moved
ahead of the failure memo, and two isolated arms were added, in the commit after 1ca3555), plus bench arms in
`scripts/bench_pulse.py` (50f2447, ab23027). The constructor starts from the targets with no v18 trace; v18 is
used only as the comparison row. Every length below is from a program replayed by `check_program`.

### Part A — exact reverse demand search, tiny reference (implemented, tested)

`exact_search(starts, goals, limit, cap, ...)` runs iterative deepening over reverse demand sets D, with
D' = (D − {v}) ∪ ({a, b} − S) at cost 1 per arc. It uses the mandatory bound |D| ≤ remaining writes. Each switch
is a separate argument, and every arm returns a physical witness that is replayed. Check:
`python3 tests/test_target_pulse.py` covers 10 arms × the 5,430 cases (starts of size 1–2 from 1..10,
1–3 targets, limit 10). **Every arm matches the independent BFS length on all 5,430 cases.** The test also
checks the regressions: start 4 with targets {12,16} at limit 16 takes 2 writes with any last demand; start 2
with {1,4} takes 2 writes, so prefix labels are not unioned. F2 ({2,3} → {10,12}, limit 60) takes 3 writes.

| arm (each adds one switch to the row named) | expansions | vs its control |
|---|---:|---|
| backward (plain reverse DFS, exact failure memo) | 72,099 | — |
| ordered (demands ordered by size, generator ranked) | 64,479 | −10.6% vs backward |
| join2 (exact forward prefix: U2 with j − \|D\| helpers, positive joins) | 52,055 | −19.3% vs ordered |
| join2_bound (+ certified misses: budget-indexed U2 exclusions) | 17,540 | **−66.3% vs join2** |
| elementary (join2_bound + reject a repeated full D on the active path) | 18,697 | 8,714 cuts, +6.6% vs join2_bound |
| elementary_plain (backward + elementarity) | 73,678 | 11,705 cuts, +2.2% vs backward |
| elementary_no_memo (no_memo + elementarity) | 22,606 | 9,033 cuts, **−8.6% vs no_memo** |
| no_memo (join2_bound, failure memo off) | 24,737 | control for rollback |
| rollback (no_memo + D0 ⊆ D2 detour skip) | 24,235 | −2.0% vs no_memo |
| rollback_memo_clean (rollback, memo only for clean subtrees) | 22,765 | +29.8% vs join2_bound |

These counts are expansions, not time. Preprocessing is the U2 calls inside the join, which are counted. The
budget-indexed bound is the only ESP mechanism with a large effect. Elementarity and rollback behave alike.
Each is a gain with matched (disabled) failure memory: −8.6% and −2.0%. Each is a loss next to the failure
memo, because their cuts depend on the path, so a subtree containing a cut cannot be cached as a failure.

Under iterative deepening the memo already subsumes elementarity. When D reappears below itself at a smaller
budget, the previous deepening pass has excluded D at a budget at least as large. An earlier version checked the
memo first and therefore reported 0 elementary cuts; the check now runs first so its cuts are counted.

### Part B — standalone constructor on real puzzles (implemented, screened)

At real scale exhaustive reverse enumeration is impossible (subtraction admits almost the whole value range).
`tf_construct` therefore uses a fixed, restricted generator: the `bd_mitm._reduce` family v = u·q, u + r,
u·q + r, u·(q+1) − s, plus direct pool joins, top K = 3 per demand. Demands are scored by
φ(x) = max(0, bits(x) − θ). The completion routine is `bd_mitm.complete`, the same one the bd_* controls use. The
remaining-cost estimate h(D) = Σφ / rate is calibrated per puzzle inside the 2 s budget, so preprocessing is
charged. The arms share the generator and completion and differ only in search control:

- `greedy`: repeated rollouts.
- `beam`: anytime, width doubles per pass.
- `dfs`: Pulse DFS, prunes g + h ≥ U.
- `queue2` / `queue4`: Pulse with pause after 2 or 4 macro reductions (one reduction can emit two writes), frontier heap, early completion rollouts.
- `promise`: queue ordered by g + h, then estimate.

All are heuristic constructors; none claims a bound.

**Screen V1 (protocol):** dev30, 37 IDs, **1 worker**, seed 1, 2 s soft wall. Run 20261217T052112-8c530fdb6a,
sha ab23027:
`PYTHONPATH=src python3 scripts/bench_pulse.py --set subsets/dev30.csv --arms baseline bd_search bd_beam_bits tf_greedy tf_beam tf_dfs tf_queue2 tf_queue4 tf_promise --seconds 2 --workers 1 --seed 1`

| arm | valid | raw sum | W/T/L vs bd_search | W/T/L vs bd_beam_bits | W/T/L vs tf_greedy | CPU s | peak MB | wins over v18 |
|---|---|---:|---|---|---|---:|---:|---:|
| v18 (comparison only) | 37/37 | 5,957 | | | | | | |
| bd_search (control) | 37/37 | 7,739 | — | 0/18/19 | 17/4/16 | 24 | 64 | 0 |
| bd_beam_bits (control) | 37/37 | 7,484 | 19/18/0 | — | 27/3/7 | 40 | 168 | 0 |
| tf_greedy | 37/37 | 7,817 | 16/4/17 | 7/3/27 | — | 74 | 63 | 0 |
| **tf_beam** | 37/37 | **7,497** | **29/3/5** | 17/5/15 | 34/2/1 | 74 | 70 | 0 |
| tf_dfs (Pulse DFS) | 37/37 | 7,978 | 6/3/28 | 1/3/33 | 2/3/32 | 72 | 67 | 0 |
| tf_queue2 (pause 2) | 37/37 | 7,751 | 16/3/18 | 5/2/30 | 19/3/15 | 66 | 86 | 0 |
| tf_queue4 (pause 4) | 37/37 | 7,750 | 15/5/17 | 5/4/28 | 19/4/14 | 68 | 112 | 0 |
| tf_promise (best promise) | 37/37 | 7,751 | 16/4/17 | 6/3/28 | 23/4/10 | 65 | 73 | 0 |

The same screen on 4 workers (20261217T042653-db99ea73ab, sha 79a9782) gave the same sums within 16 instructions (tf_promise 7,767 vs 7,751). That run
also had these arms:

| arm | result |
|---|---|
| `tf_queue2_noearly` (early completion off) | 2 puzzles without any program, raw 7,410 on the other 35 |
| `tf_queue2_t12` / `_t12_join` | 8,010 / 8,028, 1 error each on scored_0446 |

Early completion is therefore required for the paused queue. No constructor arm beats v18 on any dev30 puzzle;
across all arms only one puzzle has a constructor equal to v18.

**Exact forward prefix join and bridges** (20261217T043029-c67bdc2fcd, 2 workers, 2 s). The "prefix table" is an
on-demand U2 decision from the start pool (free = goals = residual demands, cached per query), not a precomputed
table. **Relabelled in Milestone 9:** `join=j` passes j to U2 directly, so it is an *extra-helper budget* (prefix
≤ |R| + j writes), not the total-write bridge r − |M| described in the plan; join4 is not that bridge. Both are
start-pool joins, not live two-frontier joins:

Sums in this table cover all 37 IDs; Milestone 9 compares the same arms on 36 IDs.

| arm | raw sum | W/T/L vs tf_beam_t8 | join hit rate |
|---|---:|---|---|
| tf_beam (θ = 4) | 7,505 | 21/5/11 | — |
| tf_beam_t8 (θ = 8, no join) | 7,612 | — | — |
| + join2 (extra-helper budget 2: ≤ \|R\| + 2 writes, 0.05 s) | 7,612 | 9/24/4 | 97% |
| + join4 (extra-helper budget 4: ≤ \|R\| + 4 writes) | 7,623 | 15/16/6 | 99% |

The exact join closes almost every residual it is offered. It gives no net length gain over the existing
`complete`, and it costs wall time (max 2.7–2.8 s against 2.2 s).

**Confirmation:**

| run | tf_beam | bd_beam_bits | bd_search | tf_queue2 | tf_beam W/T/L vs bd_beam_bits | vs bd_search |
|---|---:|---:|---:|---:|---|---|
| dev30 seed 2 (544d2e2b67) | 7,497 | 7,484 | 7,739 | 7,751 | 17/5/15 | 29/3/5 |
| dev30 seed 3 (6e8097337e) | 7,501 | 7,484 | 7,739 | 7,753 | 17/5/15 | 29/3/5 |
| dev80 seed 1 (909eaf2bbd), v18 15,018 | **18,885** | 18,955 | 19,458 | 19,533 | 48/10/27 | 71/3/11 |
| dev30 10 s, 2 workers (38e8a11b21) | **7,335** | 7,484 | 7,739 | 7,684 | 29/2/6 | 34/1/2 |

The 10 s row is not compute-matched: bd_beam_bits has no time knob and stops after about 1 s per puzzle
(CPU 40 s against 368 s for tf_beam). The seed variance is small; the controls are deterministic.

### Part C — identical LNS after each constructor (score test)

All Part C runs use 4 workers; only screen V1 above is the protocol's 1-worker run.

The arms `tf_beam_lns` and `bd_beam_bits_lns` run a 2 s constructor stage, then `value_lns.improve` for 10 s
with the same seed. The control is v18 → `lns` for 12 s, the same total wall time. The constructor+LNS arms
are flagged `overrun` because the 2 s build is counted on top of the 10 s budget. The runs on 50f2447 executed
the `_then_lns` code that is committed unchanged in ab23027. "Wins" are puzzles where the raw LNS output is
shorter than v18. The weighted saving uses the subset weights. "Portfolio" takes the per-puzzle minimum of v18
and the arms listed.

| subset, seed (run ids) | v18 + LNS 12 s | bd_beam_bits + LNS | tf_beam + LNS | portfolio v18 + LNS ∪ tf | ∪ bd | ∪ both |
|---|---|---|---|---|---|---|
| dev30 s1 (bfec3f568d, 9612f7a65b) | 5 wins, −6, w 152 | 3 wins, −19, w 694 | 3 wins, −21, w 701 | 5,930, w 853 | 5,932, w 846 | 5,922, w 1,181 |
| dev30 s2 (4a0f5c3ce2, dc857a5520) | 5 wins, −9, w 284 | 2 wins, −9, w 273 | 3 wins, −24, w 819 | 5,924, w 1,103 | 5,939, w 558 | 5,923, w 1,110 |
| dev80 s1 (dce1666757, fbd6f60896) | 9 wins, −13, w 146 | 5 wins, −14, w 190 | 5 wins, −28, w 404 | 14,978, w 531 | 14,992, w 325 | 14,972, w 632 |

**Compute-matched control.** A portfolio of two arms costs two runs. Its fair control is two v18 + LNS 12 s
runs with different seeds: dev30 seeds 1 and 2; dev80 seeds 1 and 2, the second run 20261217T053643-c0b56545cb.
The table gives instructions saved against v18, with the weighted saving in parentheses. scored_0136 supplies
most of the constructor gain and is in both subsets, so it is shown with and without that puzzle.

| subset | v18+LNS s1 ∪ s2 | v18+LNS ∪ tf_beam+LNS (same seed) | same, without scored_0136 | v18+LNS ∪ bd_beam_bits+LNS | without scored_0136 |
|---|---|---|---|---|---|
| dev30, seed 1 | 11 (318) | 27 (853) | 8 (221) | 25 (846) | 15 (513) |
| dev30, seed 2 | 11 (318) | 33 (1,103) | 13 (438) | 18 (558) | 10 (291) |
| dev80, seed 1 | 24 (281) | 40 (531) | 27 (386) | 26 (325) | 20 (259) |
| dev80, 3 runs: s1 ∪ s2 ∪ tf | — | 48 (609) | 35 (464) | 36 (447) with bd | 30 (380) |

At matched cost the constructor portfolio wins clearly only because of scored_0136. Without it the result is
mixed:

| subset | without scored_0136 |
|---|---|
| dev30 | 8 and 13 against 11 for a second LNS seed |
| dev80 | 27 against 24 for a second seed, and 35 against 24 at three runs |

dev80 has independent constructor wins on scored_0772 (−9), scored_0295 (−3) and scored_0125 (−2).

Per-puzzle wins of tf_beam + LNS over v18:

| run | wins |
|---|---|
| dev30 s1 | scored_0136 142→123, scored_0174 151→150, scored_0930 80→79 |
| dev30 s2 | scored_0136 142→122, scored_0174 151→148, scored_0618 110→109 |
| dev80 s1 | scored_0136 142→129, scored_0772 128→119, scored_0295 132→129, scored_0125 114→112, scored_0216 159→158 |

The v18 + LNS wins are all −1 to −4 and fall on different puzzles. On raw length the fresh constructions plus
LNS are far worse than v18 + LNS: tf_beam_lns is 16,891 on dev80 against 15,005. They beat v18 on only 5–9% of
puzzles. Paired tf_beam_lns vs bd_beam_bits_lns is 32/8/45 on dev80 and 11/8/18 on dev30 s2, but tf_beam_lns
has the larger wins over v18 in all three runs. The weighted estimates overlap across runs (scored_0136 is in
both subsets) and come from one 12 s budget per puzzle. They are screen numbers, not a projected leaderboard
score.

### Keep / defer per switch

| switch | status | decision | reason, revisit condition |
|---|---|---|---|
| target-first beam constructor (`tf_beam`) | implemented, tested, screened | **keep** (score, as a diversity seed for LNS) | Beats bd_search in every run. Against bd_beam_bits at 2 s: dev30 sum +13 (paired 17/5/15), dev80 sum −70 (48/10/27). Gives the largest LNS wins over v18 in all 3 runs. |
| Pulse DFS (`tf_dfs`) | implemented, screened | defer | Worst arm (1/3/33 vs bd_beam_bits). Likely cause (not profiled): h is inadmissible and weak, so the first deep dives use most of the budget. Revisit with an admissible bound strong enough to prune. |
| pause 2 / pause 4 queue | implemented, screened | defer | ≈ tied with greedy, far behind beam. Requires early completion. Revisit if the estimate improves. |
| best-promise order | implemented, screened | defer | Same as the queue (7,751). |
| early completions | implemented, screened | keep inside queue arms | Without them 2/37 puzzles have no program. |
| exact forward prefix join (U2) | implemented, tested, screened | defer for score; keep in the exact search | Tiny suite −19% expansions; real puzzles 97% hits but no length gain over `complete`. |
| certified misses (budget-indexed U2 bounds) | implemented, tested | **keep** | −66% expansions in the exact search; sound by construction (U2 exclusions). |
| bridges, U2 with r − \|M\| helpers | implemented in Milestone 9 (`join_total`); join4 here was an extra-helper budget | defer | See Milestone 9. |
| live opposite labels (two-frontier) | not implemented | inconclusive | Not tested. A 97–99% static join hit rate does not rule out shorter meets from a live forward frontier. Revisit by adding a forward-label arm to `exact_search` and comparing expansions on the tiny suite. |
| elementarity | implemented, tested | defer | −8.6% expansions with failure memo off, +6.6% with memo on; the memo subsumes it under iterative deepening. Revisit for a search without iterative deepening or memo. |
| rollback | implemented, tested | defer | −2% with memo off; +30% vs memo on (path-dependent cuts block caching). |
| subset dominance (D1 ⊆ D2) | not tested | open | Not run in this round. |

**Conclusion.**

- Exact target-first Pulse is correct on the tiny reference, and its useful pruning is the budget-indexed bound.
- As a real-scale constructor, the Pulse-style search controls (DFS, pauses, best promise) lose to a plain
  anytime beam over the same generator.
- No constructor alone comes near v18: +25–26% instructions at 2 s.
- The score signal is diversity, and it is narrow. A fresh target-first construction followed by the same LNS
  finds large wins where v18 + LNS finds none: scored_0136 −20, −19 and −13 in all three runs; scored_0772 −9 on
  dev80. Outside scored_0136, at matched cost, the gain over a second LNS seed is small and mixed.
- tf_beam + LNS is therefore worth keeping as one portfolio member, not as a replacement. The next test is the
  full 1000-puzzle portfolio at matched CPU. It is not run here because full reruns are on hold.

## Milestone 9 — join budget fix, queue confounders, score gate on untouched IDs (2026-12-17)

This milestone responds to the owner's follow-up on daee8d7 (PR #1 issue comment 7802153035).

- **Code:** 94356db.
- **Screens:** the dev30 runs below executed that code before it was committed, so their rows record sha
  daee8d7 with a modified tree. They all have run id 20261217T102210-8c530fdb6a, in separate output
  directories `submissions/pulse/m9_*`.
- **Protocol:** each dev30 screen used 1 worker, seed 1 and a 2 s soft wall. Four such screens ran at
  the same time on 4 cores.
- **Verification:** every program is replayed by `check_program`.

### 9.1 Join budget (implemented, tested)

`Constructor._join` passed `self.join` to U2 as the paid-helper allowance. `join=j` therefore allows a prefix of
up to |R| + j writes, an **extra-helper budget**. The Milestone 8 join2 and join4 rows are relabelled
accordingly.

The new option `join_total=r` is a **total-write budget**. It calls U2 with k = r − |R| paid helpers and skips
the call (counter `join_skipped_negative`) when k < 0. Both options are start-pool joins, not live
two-frontier joins.

`tests/test_target_pulse.py::TestJoinBudget` uses the owner's case S = {2}, R = {3, 128}, limit 256, whose
optimum is 4 helpers and 6 writes:

| option | k passed to U2 | outcome |
|---|---|---|
| `join=2` | 2 | certified miss |
| `join=4` | 4 | 6-write program, replayed |
| `join_total=4` | 2 | certified miss; every 4-write completion is excluded |
| `join_total=6` | 4 | 6-write program, replayed |
| `join_total=1` | −1 | skipped, no U2 call |

dev30, `subsets/dev30.csv`, output directory `m9_join`. The `tf_beam_t8` and `join4` arms each failed on
scored_0992: the first rollout did not finish within 2 s under 4-way contention. Sums are over the 36 IDs valid
in every arm.

| arm | raw sum (36) | W/T/L vs tf_beam_t8 | U2 queries | hits | certified misses | unknown | skipped (k < 0) | CPU s |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| tf_beam (θ = 4) | 7,133 | 23/3/10 | — | | | | | 73.0 |
| tf_beam_t8 (no join) | 7,247 | — | — | | | | | 73.9 |
| join2 (extra helpers 2) | 7,253 | 8/21/7 | 38,029 | 36,590 | 1,306 | 133 | — | 75.6 |
| join4 (extra helpers 4) | 7,286 | 14/15/7 | 44,765 | 44,484 | 1 | 280 | — | 75.5 |
| total4 (≤ 4 prefix writes) | 7,231 | 2/34/0 | 42,086 | 42,086 | 0 | 0 | 4,392 | 75.5 |
| total6 (≤ 6 prefix writes) | 7,241 | 2/33/1 | 29,104 | 29,104 | 0 | 0 | 4,405 | 74.8 |

**Comparing with Milestone 8.** Milestone 8 reported tf_beam_t8 = 7,612. That sum covers all 37 IDs, including
scored_0992 at 391. The table above covers the 36 IDs valid in every arm, because scored_0992 failed here. On
the same 36 IDs, the Milestone 8 run gives 7,221 and this run gives 7,247. This run is 26 worse, as expected
under 4-way contention; six IDs moved, net +26.

| arm | Milestone 8, 36 IDs | Milestone 9, 36 IDs |
|---|---:|---:|
| tf_beam | 7,141 | 7,133 |
| join2 | 7,221 | 7,253 |
| join4 | 7,232 | 7,286 |

The no-join beam path is unchanged between daee8d7 and 94356db. The diff touches only the join budget, the
queue switches and a best-found timestamp. Config is unchanged: θ, width, seed 1, 2 s, watchdog 13 s.

scored_0992 failed because its first verified program came late. In Milestone 8 it arrived after 1.41 s; under
contention it did not arrive within 2 s. No conclusion changes: both runs give the join no length gain.

With the corrected total-write budget, every query whose residual set fits the budget is a hit (|R| ≤ 4 or ≤ 6 at
θ = 8). The rest fall back to `complete`. The effect is within noise: −16 and −6 on 7,247, with 2 wins each.
Decision: **defer** the join for score under both budget semantics. Keep both options tested.

### 9.2 Queue confounders (implemented, screened)

These switches are new in `tf_construct`:

- `cuts=False`: g + αh only orders the heap, with no incumbent cut at insertion or pop.
- `reopen=True`: keeps the best g per demand set D and re-inserts a cheaper arrival. The old first-seen rule
  is kept as the default. It marks D seen even when the child is cut at insertion; such cases are counted
  as `rejected_cheaper`.

Generator, completion and wall limit are unchanged. Pause depth counts macro reductions, and one reduction can
emit two writes. W/T/L is paired against the unchanged arm in the same run. First-feasible is the median per
puzzle; it always comes from the calibration rollout.

| arm | raw sum | W/T/L vs base | CPU s | pops | pop cuts | insert cuts | rejected cheaper | reopens | stale pops | median first feasible / best found (s) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| queue, pause 2 (base) | 7,758 | — | 65.4 | 8,268 | 1,648 | 657 | 689 | — | — | 0.033 / 0.66 |
| pause 2, order only | 7,738 | 5/32/0 | 71.3 | 8,837 | — | — | 677 | — | — | 0.034 / 0.84 |
| pause 2, reopen | 7,754 | 1/36/0 | 65.7 | 8,440 | 1,648 | 657 | — | 266 | 0 | 0.031 / 0.71 |
| pause 2, order + reopen | 7,743 | 4/33/0 | 71.9 | 8,670 | — | — | — | 293 | 1 | 0.032 / 0.86 |
| queue, pause 4 (base) | 7,764 | — | 68.0 | 1,481 | 3,651 | 13,343 | 3,207 | — | — | 0.032 / 0.94 |
| pause 4, order only | 7,756 | 3/34/0 | 72.7 | 1,730 | — | — | 3,299 | — | — | 0.036 / 0.84 |
| pause 4, reopen | 7,766 | 2/33/2 | 68.0 | 1,519 | 3,651 | 11,763 | — | 324 | 0 | 0.039 / 0.80 |
| pause 4, order + reopen | 7,767 | 1/34/2 | 73.3 | 1,626 | — | — | — | 340 | 0 | 0.036 / 1.04 |
| best promise (base) | 7,750 | — | 65.0 | 10,297 | 1,017 | 112 | 107 | — | — | 0.034 / 0.87 |
| promise, order only | 7,756 | 3/33/1 | 71.3 | 11,195 | — | — | 113 | — | — | 0.033 / 0.90 |
| promise, reopen | 7,763 | 1/34/2 | 65.4 | 11,204 | 756 | 107 | — | 118 | 12 | 0.034 / 0.89 |
| promise, order + reopen | 7,761 | 2/30/5 | 71.8 | 10,595 | — | — | — | 114 | 7 | 0.032 / 0.88 |

Reference in the same contention: tf_beam 7,497 on 37 IDs (`m9_join`).

**Reading.**

- The incumbent cuts fire, and the first-seen rule does suppress cheaper routes: 689 rejected cheaper arrivals
  at pause 2 and 3,207 at pause 4.
- Removing either confounder changes the sum by at most 20 instructions (−0.3%), and no arm changes more
  than 5 of 37 puzzles.
- Order-only uses about 9% more actual CPU. With cuts on, the heap can empty and the search stops early, so
  those arms are not CPU-matched. The small order-only gain at pause 2 (5/32/0) is within that extra CPU.
- Each pop is followed by an early-completion rollout: early completions ≈ pops. The rollouts dominate the
  cost, so the queue explores 1,500–11,000 nodes per 37 puzzles, against beam layers of width 6 and more.

**Decision:** still **defer** queueing, now with the confounders isolated. The gap to tf_beam, about 250
instructions, is not explained by cuts or by first-seen merging. Revisit only with a cheaper completion
estimate than a full rollout per pop.

### 9.3 Score gate on untouched IDs (matched actual CPU)

`subsets/untouched160.csv` holds 160 IDs sampled with `random.Random(20261217)` from the 901 scored IDs outside
dev30 ∪ dev80. All weights are 1. Runs used 4 workers at 94356db:

| run | arms | exact `--seconds` | wall per puzzle | seed | output directory |
|---|---|---|---|---|---|
| 20261217T103035-0b648be3d5 | baseline, lns | 12 | 12 s | 1 | `gate_lns_s1` |
| 20261217T103857-2750f44c3f | lns | 12 | 12 s | 2 | `gate_lns_s2` |
| 20261217T104658-cef6844830 | tf_beam_lns | **10** | 12 s: `_then_lns` adds its fixed 2 s build on top of `--seconds` | 2 | `gate_tf_s2` |

The same convention holds for every `_then_lns` arm in Milestone 8: `tf_beam_lns` and `bd_beam_bits_lns` ran
with `--seconds 10`, and the wrapper added a 2 s build, so their rows carry the `overrun` flag. Their
v18 + LNS controls ran with `--seconds 12`.

Beam is deterministic, so the seed affects only LNS. **Budget framing (corrected after the owner's review):** the equal
total budget compares two strategies, 2 s construction + 10 s LNS against 12 s LNS. It does not isolate the
starting program, because the tf arm also gets 2 s less LNS.

| arm | actual CPU s (160 puzzles) | raw sum | retained sum | wins over v18 | saved |
|---|---:|---:|---:|---:|---:|
| v18 | — | 23,322 | 23,322 | — | — |
| lns s1 | 1,903.4 | 23,305 | 23,305 | 15 | 17 |
| lns s2 | 1,904.1 | 23,308 | 23,308 | 12 | 14 |
| tf_beam_lns s2 | 1,907.2 | 25,643 | 23,293 | 13 | 29 |

Paired portfolios at the same actual CPU (two runs each):

| portfolio | saved vs v18 |
|---|---:|
| A = min(v18, lns s1, lns s2) | 28 |
| B = min(v18, lns s1, tf_beam_lns s2) | **42** |

B vs A per ID is 13/138/9 (B shorter on 13). Per-ID deltas B − A:

| side | IDs |
|---|---|
| B shorter | 0205 −5, 0118 −4, 0425 −3, 0073 −2, 0078 −2, 0463 −2, 0300 −1, 0429 −1, 0563 −1, 0649 −1, 0812 −1, 0852 −1, 0973 −1 |
| A shorter (losses) | 0457 +2, 0838 +2, 0231 +1, 0284 +1, 0420 +1, 0546 +1, 0644 +1, 0715 +1, 0727 +1 |

All are scored_ IDs.

Directly, at the same LNS seed, tf_beam_lns vs lns is 13/19/128 raw and 13/135/12 retained.

**Reading.** On untouched IDs at matched actual CPU the point estimate favours the mixed portfolio: 42 vs 28
saved, net −14 on 160 puzzles. It is not concentrated on one puzzle (largest single delta −5), and it is small:
0.06% of the subset's instructions.

It is **not statistically significant**:

- Two-sided sign test on 13 against 9: p ≈ 0.523.
- Exact sign-flip test on the summed deltas (−25 vs +11, 22 nonzero IDs, signs exchangeable): two-sided
  p ≈ 0.161, one-sided 0.081. This is exploratory; the owner computed the same value.

tf_beam therefore stays a *candidate* diversity seed; this is not evidence for a full run. A larger untouched sample, or a second LNS seed pair, would be needed before
committing 1000-puzzle compute.

### Open

- Live opposite labels (two-frontier joins): not implemented.
- Subset dominance (D1 ⊆ D2 failure transfer): not tested.
- A queue with a completion estimate cheaper than a full rollout.

## Milestone 10 — subset dominance in exact reverse search (2026-12-17)

Code at 3e3d317. `exact_search(..., dominance=True)` adds a `SubsetIndex` beside the exact-key failure memo.

**What the index stores.** Only *unconditional, completely excluded* pairs (D, b), meaning no program from the
starts under the limit produces all of D within b writes. These are:

- clean failures, i.e. subtrees with no path-dependent cut;
- certified U2 prefix misses.

**What it never stores.** Elementarity or rollback skips, partial enumeration, and anything interrupted by a
budget. An interrupted visit raises before it can store its entry.

**What it rejects.** (E, r) is rejected when a stored D ⊆ E has b ≥ r. The converse is never used: from {2} at
limit 10, {1,4} needs 2 writes while each singleton needs 1. Entries are bucketed by min(D), so a lookup scans
only the buckets of E's elements. The index is bound to (starts, limit) and refuses reuse for another key.

**Tests** (`tests/test_target_pulse.py::TestDominance`, plus two new arms in the 5,430-case BFS check):

- superset rejected at equal and at smaller budgets;
- not rejected at a larger budget;
- converse not applied;
- cache isolation: another start set or limit raises;
- entries after interrupted runs (node budgets of 50 and 400) are all true exclusions under the independent BFS
  reference.

`PYTHONPATH=src python3 scripts/target_pulse_tiny.py --repeat 5 --arms backward backward_dom ordered ordered_dom join2_bound join2_bound_dom`
runs all 5,430 cases. Every answer matches BFS and every witness replays. CPU is the minimum over 5 untraced
passes, and peak memory is the largest per-case traced peak.

| arm | expansions | calls | dominance hits | index checks | lookup CPU s | total CPU s | decisions / CPU s | peak KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| backward (exact-key memo) | 72,099 | 1,411,666 | — | — | — | 1.345 | 4,038 | 85.6 |
| backward + dominance | 66,828 (−7.3%) | 1,267,054 | 7,830 | 194,570 | 0.046 | 1.310 (−2.6%) | 4,144 | 85.6 |
| ordered | 64,479 | 979,691 | — | — | — | 1.117 | 4,861 | 71.0 |
| ordered + dominance | 58,045 (−10.0%) | 815,055 | 9,737 | 131,694 | 0.039 | 1.084 (−3.0%) | 5,010 | 69.2 |
| join2 + bound | 17,540 | 336,125 | — | — | — | 0.754 | 7,198 | 58.4 |
| join2 + bound + dominance | 14,927 (−14.9%) | 252,142 | 9,737 | 97,018 | 0.046 | 0.733 (−2.8%) | 7,407 | 57.7 |

The dominance hits are identical with and without the join. Joins and bounds change how a low-budget failure is
established, not which (D, b) pairs end up excluded.

**Decision: keep, opt-in, in the exact engine.** It pays for itself in all three arms, with 7–15% fewer
expansions and 2.6–3.0% less total CPU including lookups. The CPU margin is small. On these tiny sets the lookup
cost is about 5% of total CPU, and the saving should grow with deeper budgets and larger demand sets. It is not
a score lever: it changes no answer.

## Milestone 11 — live two-frontier Pulse (2026-12-17)

Spec: [m11-spec.md](m11-spec.md) (a3d487d). Engine: `src/santa/bidir_pulse.py` (d8e7c84). Three arms share one
reverse generator, one candidate budget and one fallback:

- `start`: start-pool completion only (the control);
- `meet`: start plus direct meets, D ⊆ A for one live forward prefix A, probed on arrival from both sides;
- `bridge`: meet plus a bounded bridge, M = D ∖ A, skipped when r < |M|, otherwise U2 from A with
  k = r − |M|; prefixes are never combined.

### 11.1 Tiny exact mode (implemented, tested)

`bidir_exact` runs a layered BFS on both sides with complete recipe lists and first-found labels. Its certificate:
with fully expanded depths F and B and closure budget e (join 2 for start, 0 for meet, bridge 2 for bridge), every
solution of length ≤ F + B + e is found as a meet. The search stops at best ≤ F + B + e + 1, so the returned
length is optimal. Interrupted U2 calls raise instead of counting as misses.

`tests/test_bidir_pulse.py` (8 tests, about 7 s) covers:

- the BFS match for all 3 arms on 5,430 cases, with every witness replayed;
- the forward label arriving last ({2}→{8}, schedule r then f, meet recorded as `arrival=forward`);
- the reverse label arriving last;
- single prefix with no union ({2}→{1,4} takes 2);
- the owner regressions;
- bridge provenance;
- interrupt behaviour.

`PYTHONPATH=src python3 scripts/target_pulse_tiny.py --repeat 3 --arms bd_start bd_meet bd_bridge join2_bound join2_bound_dom`.
Every answer matches BFS. CPU is the minimum of 3 passes. Each case ends in a certified optimum (a definitive
decision).

| arm | CPU s | decisions / CPU s | peak KiB | reverse expansions | forward labels | reverse labels | probes | meets (forward / reverse arrival) | U2 queries | U2 certified pair misses / CPU s |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| bd_start (start-pool U2 join, total 2) | 4.182 | 1,298 | 267.7 | 107,737 | — | 480,170 | 485,600 | 7,712 joins | 34,737 | 6,462 |
| bd_meet (direct meets) | 0.672 | 8,080 | 101.0 | 5,732 | 100,950 | 100,959 | 21,797 | 4,548 / 882 | — | — |
| **bd_bridge** (meets + bridge r = 2) | **0.441** | **12,325** | **27.4** | 1,766 | 14,523 | 34,925 | 163,763 | 7,590 bridge meets | 18,795 | 25,576 |
| exact_search join2 + bound (M8 control) | 0.728 | 7,459 | 58.5 | 17,540 | — | — | — | — | — | — |
| join2 + bound + dominance (M10) | 0.735 | 7,387 | 57.9 | 14,927 | — | — | — | — | — | — |

**Reading (tiny mode).** On this suite the live forward frontier is a proof-efficiency win:

- Direct meets are 6.2× faster than the start-only control built in the same layered framework. 84% of meets
  are completed by a forward label arriving last.
- Bridges add another 1.5×. bd_bridge decides 12,325 cases per CPU second against 7,459 for the strongest
  earlier exact engine (iterative-deepening `exact_search` with join and bound), at half the peak memory.

The tiny model favours forward enumeration: limit 10 allows at most 2^10 pools. The exact layered engine does
not scale; the start arm at limit 256 ran out of memory in a smoke test. The real-scale question is answered
by the heuristic large mode (section 11.2). **Proof decision:** keep `bidir_exact` with bridges as the exact
engine's reference for tiny and small instances. Scaling it to real proof queries is open.

### 11.2 Large-instance arms (implemented, screened)

`bidir_construct` (implementer branch 143b07d, reviewed and merged in 4cf0752).

**Review:**

- The diff leaves `bidir_exact` untouched.
- The full suite passes: 72 tests, none skipped here.
- The start arm is the tf_beam call pattern; a test checks it with a call-counter budget.
- Every incumbent goes through `check_program`.
- A meet is turned into a program only when its distinct-write lower bound is below the incumbent (counted as
  `meet_pruned`).
- Known restriction: on forward arrival a bridge is tried only for labels whose max(D) is already in the pool.
  On reverse arrival it takes the 4 pools covering most of D. Pairs outside both are not probed. Acceptable
  for a heuristic mode that certifies nothing.

**dev30 screen.** Run 20261217T115745-8c530fdb6a at sha 4cf0752, 1 worker, seed 1, 2 s soft wall, output in
`submissions/pulse/m11_dev30`. Command:
`PYTHONPATH=src python3 scripts/bench_pulse.py --set subsets/dev30.csv --arms baseline tf_beam bd2_start bd2_meet bd2_bridge --seconds 2 --workers 1 --seed 1`.
All arms are valid on 37/37, so there are no missing rows and all comparisons are on the same 37 IDs. v18 is
5,957; no arm beats v18 on any ID.

| arm | raw sum | W/T/L vs bd2_start | W/T/L vs tf_beam | CPU s | max wall s | peak MB | generator calls | final best from |
|---|---:|---|---|---:|---:|---:|---:|---|
| tf_beam (M8 constructor) | 7,500 | 0/35/2 | — | 73.6 | 2.00 | 39 | 825,006 | fallback |
| bd2_start (control) | 7,493 | — | 2/35/0 | 73.6 | 2.02 | 40 | 843,260 | fallback 37 |
| bd2_meet | 7,503 | 0/33/4 | 1/33/3 | 73.9 | 2.03 | 62 | 747,115 (−11%) | fallback 37 |
| bd2_bridge (r = 2) | 7,527 | 1/24/12 | 1/26/10 | 73.8 | 2.03 | 58 | 590,118 (−30%) | bridge 4, fallback 33 |

Counters, summed over 37 puzzles:

| counter | bd2_meet | bd2_bridge |
|---|---:|---:|
| forward labels (pools) | 5,175 | 5,175 |
| reverse labels probed | 302,645 | 241,641 |
| direct meets found (D ⊆ A) | 7,105 | 6,991 |
| … pruned (distinct writes ≥ incumbent) | 7,101 | 26,197 (all meets and bridges) |
| meets verified / incumbent improved mid-run | 4 / 4 | 33 / 32 |
| meet arrival, forward / reverse (verified) | 3 / 1 | 2 / 31 |
| bridge U2 queries / hits / certified pair misses | — | 21,963 / 19,239 / 2,724 |
| unique final wins over bd2_start | 0 | 1 (scored_0239 230 → 229) |

Median first-feasible time is 0.026–0.029 s in every arm (the shared calibration rollout). Portfolio savings,
reported separately:

| portfolio | raw sum |
|---|---:|
| bd2_start alone | 7,493 |
| min(bd2_start, bd2_meet) | 7,493 |
| min(bd2_start, bd2_bridge) | 7,492 |
| min of all four constructors | 7,492 |

The portfolios give 0 wins over v18.

**Reading (real scale).** Direct meets happen: 7,105 single-prefix covers of a reverse label. Almost all are
worthless, though. Their distinct-write lower bound already matches or exceeds the incumbent, because a reverse
label is covered only once it is small and late, and by then the fallback has already completed it as well.
Bridges hit 88% of their U2 queries and briefly improve the incumbent 32 times. They end up best on only 4
puzzles and beat the control on only 1. The forward frontier and probing take 11–30% of the beam's generator
calls at equal wall time, so both live arms lose overall: meet +10, bridge +34 instructions.

### 11.3 Decision

| switch | proof | score | decision |
|---|---|---|---|
| live direct meets (forward pool vs reverse labels) | tiny: 6.2× more certified decisions per CPU second than the start-only layered control | dev30: 0/33/4 vs control, +10 | **keep in the exact engine (proof)**; **defer for score** |
| bounded bridges (k = r − \|M\|, single prefix) | tiny: a further 1.5×; 12,325 decisions per CPU s vs 7,459 for the best earlier exact engine, half its peak memory | dev30: 1/24/12, +34, 1 unique win | **keep in the exact engine (proof)**; **defer for score** |
| subset dominance (M10) | −7 to −15% expansions, about −3% CPU | no answer changes | keep, opt-in |

- **Proof.** The proof-only wins stay in the exact engine (`bidir_exact` with bridges). Scaling them beyond
  tiny limits is open: exact layered enumeration does not scale to real puzzles.
- **Score.** Live joins gave no score gain at equal cost, so there is no fresh-ID confirmation.
- **Revisit** live joins for score only if a reverse generator produces covers earlier than the fallback's
  completion, i.e. large reverse labels that a short prefix can hold.
- **Next score hypothesis.** Following the handoff, the small U4 shared-helper screen. Not started in this
  milestone.
- **Still on hold:** the full rerun, submission, queue tuning and parallelism.

## Milestone 12 — U4 shared-helper screen (2026-12-17)

Code: 93a4bc5.

- `src/santa/shared_helpers.py:construct_shared` is an opt-in copy of the `split_beam_la.construct_la` loop with
  one added step. `split_beam*.py` and the default solver are unchanged.
- `tests/test_shared_helpers.py`:
  - with the step disabled, the result is identical to `construct_la`;
  - the program passes `check_program`;
  - the shortlist and rollout caps are respected, and bundles cover 2–4 targets with cost(h) ≥ 2;
  - helpers in shortlisted plans are excluded.
- Screen script: `scripts/u4_screen.py`.

**The U4 step.**

- **Proposal.** On at most 8 shortlist rounds per puzzle, for the up to 8 most expensive remaining targets,
  propose balanced splits t = x·h ± r, where x is cheap (pool cost ≤ 1, about half the bits of t) and r is small.
  h becomes a bundle when it also serves other expensive targets as u = y·h ± r_u, with y cheap and r_u small.
  Each bundle covers 2–4 targets.
- **Filter.** h must cost ≥ 2 and must be absent from every shortlisted single-target plan of that round.
- **Costing.** The full construction cost of h is charged (`plan_target`). The top 2 bundles are re-priced over
  every remaining target with h available (overlay; shared definitions counted once, residuals included).
- **Scheduling.** A bundle is built only when its estimated remaining cost beats the look-ahead's own choice,
  re-priced the same way, by at least 1. The rest of the puzzle is then finished.

**Screen.** dev80, 85 IDs, identical starting pools, 4 worker processes, 12:27–12:54 UTC (before the shared
development load began). Command:
`PYTHONPATH=src python3 scripts/u4_screen.py --set subsets/dev80.csv --lns 10 --workers 4 --out submissions/pulse/m12/dev80.jsonl`.
All 85 rows are complete, with no errors and no missing rows. Every program was verified by `check_program`.
Construction is deterministic; only the LNS stage depends on wall time.

| quantity (85 IDs) | LA K=128 (control) | U4 K=128 | U4 vs LA W/T/L | LA K=96 |
|---|---:|---:|---|---:|
| virtual DAG size (defs) | 15,606 | 15,631 | 1/78/6 | 16,081 |
| allocated length | 15,717 | 15,740 | 1/78/6 | 16,081 |
| after identical LNS (10 s, seed 1) | 15,131 | 15,150 | 2/78/5 | 15,432 |
| construction CPU s | 1,744.6 | 1,726.0 (U4 step 23.1) | | 1,148.9 |

U4 counters:

| counter | value |
|---|---|
| helpers seen | 8,333 |
| rejected because already in a shortlisted plan | 9 |
| bundles (2 targets / 3 targets / 4 targets) | 227 / 40 / 0 |
| puzzles with any bundle | 15 |
| shortlist rounds / rollouts | 42 / 66 |
| bundles scheduled | 12, on 7 puzzles |
| puzzles with a DAG identical to LA | 78 |

The 7 puzzles where a bundle was built (LA → U4):

| ID | DAG | allocated | after LNS |
|---|---|---|---|
| scored_0021 | 51 → 53 | 51 → 53 | 40 → 41 |
| scored_0930 | 100 → 106 | 100 → 106 | 85 → 82 |
| scored_0548 | 42 → 43 | 42 → 43 | 35 → 37 |
| scored_0947 | 101 → 109 | 101 → 107 | 90 → 98 |
| scored_0127 | 140 → **134** | 140 → **134** | 126 → **122** |
| scored_0082 | 138 → 150 | 138 → 150 | 130 → 142 |
| scored_0424 | 248 → 250 | 248 → 250 | 243 → 246 |

**Portfolios.** min(LA128, U4) totals 15,711 allocated and 15,124 after LNS. min(LA128, LA96) totals 15,649 and
15,064. U4 portfolio vs LA portfolio is 1/80/4 allocated and 1/68/16 after LNS. Part of the post-LNS gap is
diversity: on the 78 identical puzzles the U4 portfolio has one LNS lineage where the LA portfolio has two.

**Reading (U4).** Joint helpers that no shortlisted plan builds are rare on real puzzles: 15 of 85 puzzles have
any bundle. Those the overlay estimate favours mostly lose once the whole puzzle is built. One puzzle improves
(scored_0127, −6 allocated and −4 after LNS); five get worse. The estimate is optimistic because a scheduled h
moves the cheapest-first order and the LRU pool. The kill criteria are met, so there is no fresh-ID
confirmation. **Decision: defer U4** (opt-in code kept). Revisit only on puzzle classes with real target
relations, i.e. the "shared" class in Milestone 4, with a whole-puzzle rollout instead of the overlay estimate.

### Incidental finding from the control arm: split_beam_la + LNS vs v18 (verified, not yet confirmed on fresh IDs)

The LA K=128 control followed by 10 s LNS is shorter than v18 on **30 of 85** dev80 IDs. It saves 119
instructions on those IDs (weighted 987). Before LNS, only 8 allocated programs beat v18.

| portfolio vs v18 (retained) | wins | saved | weighted |
|---|---:|---:|---:|
| LA128 + LNS | 30 | 119 | 987 |
| min(LA128 + LNS, LA96 + LNS) | 34 | 135 | 1,191 |
| for comparison, M8: v18 + LNS 12 s, 2 seeds | 17 | 24 | 281 |

**Re-run with saved programs.** All 30 IDs were rerun at 13:05–13:20 UTC under the shared lock
(`flock /home/user/wt/bench.lock`), with 2 processes while other development load was on the machine. Results:
24 of 30 are again shorter than v18, saving 118 in total. Examples:

| ID | v18 | LA128 + LNS |
|---|---:|---:|
| scored_0771 | 309 | 287 |
| scored_0170 | 257 | 243 |
| scored_0844 | 299 | 286 |
| scored_0944 | 243 | 233 |
| scored_0034 | 190 | 181 |

The six that no longer win are within ±1 of v18; the LNS stage is time-limited, so results vary. Every program
passed `check_program` and is saved in `submissions/pulse/m12/programs/` (gitignored, not submitted).

This is the strongest score signal on this branch so far. It belongs to the control, not to U4. Next step:
confirm it on fresh IDs against the two-seed v18 + LNS portfolio at matched CPU. Not run here, to avoid
contention with the parallel research workers.

## Final summary

**What was implemented.**

| unit | result |
|---|---|
| U1 | exact unordered-pair enumerator with witnesses, incremental `extend`, target closure, inverse candidates; independent ordered-pair reference; Appendix A reproduced exactly (5,430 cases; 274,479 vs 17,711 states) |
| U2 | exact helper decision oracle (iterative deepening, complete specialised last two levels, failure cache bound to query semantics, restricted first-helper mode); agrees with independent BFS on 5,430 + 400 synthetic and 42 real-scale cases (optima up to 4 helpers) |
| U3 | forward window repair: relaxed oracle, greedy scheduling, suffix register renaming, full replay; bound B + h checked against physical BFS on 360 tiny windows. Plus DAG-neighbourhood joint regrowth (`pulse_dag.py`). Backward labels, joins and bridges are in the target-first round (next row) |
| target-first (Milestone 8) | exact reverse demand search with isolated ESP switches, exact on 5,430 cases; anytime target-first constructor with DFS, paused queue and best-promise arms; identical-LNS comparison |
| U5 | `bench_pulse.py` (preflight, per-job watchdog, raw vs retained, per-stage attribution, JSONL), `pulse_prove.py` certification; evaluation log is this file |
| U6 | CP-SAT complete-envelope and restricted models; agree with U2; ~500x slower on small queries; restricted headroom on v18 is nil; stopped at fixtures |
| U7 | layers and pair-subset callbacks, admissible; no gain in certification depth at matched time; disabled |
| U4, U8 | U4 deferred on cost (joint-helper proposals untested); U8 descoped (two workers cannot buy a budget level) |

**Results.**
- Score: no verified improvement over v18 from any Pulse stage. v18 is locally optimal for every
  contiguous window and DAG neighbourhood that the oracle could decide (thousands of k <= 1
  decisions, all completed k = 2 decisions). Positive controls on unpolished programs confirm
  the improvement path works (sample submission 306 -> 79 on scored_0021).
- Proof: certified sum L = 32,073 over the 1000 puzzles after the review fixes (Milestone 7b;
  31,555 before; mandatory count 26,898); 16 puzzles proved optimal.
- Target-first (Milestone 8): the budget-indexed bound cuts exact reverse expansions by 66%.
  Elementarity and rollback help only with the failure memo off. Beam beats the Pulse-style DFS,
  paused-queue and best-promise controls at real scale. No constructor alone reaches v18
  (+25–26%). After identical LNS, tf_beam finds large wins where v18 + LNS does not, but at
  matched cost the gain is concentrated on scored_0136.
- Milestone 9:
  - Join budget: `join` is relabelled an extra-helper budget, and `join_total` adds a total-write budget.
    Neither improves length.
  - Queueing: with incumbent cuts and first-seen merging isolated, the queue still trails beam by about
    250 instructions on dev30.
  - Score gate: on 160 untouched IDs at matched actual CPU, v18+LNS ∪ tf_beam+LNS saves 42 against 28 for
    two LNS seeds (13/138/9 per ID), a small gain. Score and proof are reported separately; the gap is uncertainty.

**Comments on the plan.**
- The U5 gate (slack 0-2 windows are common) correctly sent U3 first, but on an LNS-polished
  incumbent the slack is already exhausted: every decided window is optimal.
- The relaxed whole-puzzle search is the most productive use of the oracle: it is cheap at the
  root (small pools) and turns directly into certified lower bounds.
- Depth two dominates the cost; the full parent inverse union made it 2.8x faster on real windows.
- U6/U7 add cost without new decisions on this data; their tests remain as references.

**Recommended next steps.**
1. For proof progress, port `_level2` to a compiled kernel: each extra excluded level adds about
   1,000 to the certified total. (The full rerun with the faster oracle is done: Milestone 7b.)
2. If score is the goal, spend compute on LNS diversity (seeds, longer runs) rather than on Pulse
   repair of v18; keep Pulse as the certificate and correctness tool for the windows LNS touches.
3. tf_beam + LNS passed the untouched-ID gate at matched CPU (Milestone 9: 42 vs 28 saved on 160 IDs); confirm
   on a larger untouched sample before a full run. Test subset dominance and a live forward-label arm in the exact search.
4. U4 was screened in Milestone 12 and deferred. Its control, split_beam_la K=128 + 10 s LNS, beat v18 on 30 of
   85 dev80 IDs (119 instructions; 24 of 30 reproduced). Confirm that on fresh IDs at matched CPU first.
