# pilot3 N (`pilot3_retry`): frozen protocol for the no-retry control (issues #6 and #8)

Manifest hash `39b05cb02807b42c`. Branch `pilot3/n-retry` from `pilot3/manifest` @ d1e1732 (solver base `pilot2/integration` 4f6f26a).
Runner `scripts/pilot3_retry.py`, adapter `src/santa/pilot3_retry.py`, tests `tests/test_pilot3_retry.py` (11 pass). Cap 1,800 CPU-s, whole ledger.

## What was already known when this was frozen (stated plainly)
- Pilot2's results for this very anchor, the 14 `c14_order` IDs and both seeds are known to me: pre-LNS lengths for A (squeeze + conditional
  96) and B (= R here, because R8 returned an exact 128 program on every c14 non-exact pool, so B never retried), the 10 s LNS retained
  results of A and B, the retry choices (A chose 96 on 0357, 0494, 0968; kept 128 after a worse retry on 0447, 0759) and the
  pilot2 B-A result. Arm N (squeeze, never retry) has no stored LNS result except where it equals A's program (A kept 128), where the
  stored A rows would be reused.
- No LNS run of this study had been started or read when this file was committed. Construction (`build`) had not been run either.

## Arms (all start from the same anchor K=128 DAG, built once per puzzle)
A = `virtual_registers.squeeze` + `rank_pipeline.select` over the 128 and conditional 96 result; N = the same squeeze 128 program,
never retry; R = `rank_schedule.schedule_squeeze` (R8) on the same 128 pool, never retry. N and R may enter LNS with rebuild writes;
they are kept as they come (a missing legal program is a failure and is reported, never substituted). All entering programs are
verified with `check_program`; the best verified start is retained if LNS loses (retained = LNS output only if verified and not longer).

## Contrasts (first minus second, negative = first shorter, puzzles are the unit, seeds 0 and 1 averaged)
R-N scheduling alone; N-A removing the retry; R-A combined. Reproduction: R must equal pilot2 B's 128 program hash on every ID;
A must equal pilot2 A's selected hash and choice; N must equal pilot2's squeeze-128 hash (`repro`). A non-exact R8 result is reported
as a residual miss with its difference from B.

## Measures
- Primary: retained verified length after identical 10 s LNS, seeds 0 and 1.
- Secondary: matched total CPU. Per ID, budget = max over arms of pre-LNS CPU + 10 s; arm LNS = budget - own pre-LNS CPU, quantised to
  0.5 s (only so timer noise cannot split identical jobs), no cap. Pre-LNS CPU is the logical cost as if the arm ran alone:
  A = build128 + squeeze + (build96 + squeeze96 if squeeze 128 is not exact); N = build128 + squeeze; R = build128 + R8. One physical
  build serves all arms; the logical charge is what is compared, and the actual process CPU goes in the ledger.
- Runtime (pre-LNS CPU) is reported separately from length.

## Reuse rule
A stored pilot2 LNS row (`rank_alloc2x2-data/lns_noprog.jsonl`) is a measurement for a job only if all of these match: behaviour id
(hash of the sources of value_lns, path_relinking, verify, io, rank_pipeline, rank_baseline; pilot2's base a80daa0 and HEAD are
byte-identical here, checked at run time), puzzle id, program sha, LNS configuration (`improve(time_limit, seed)`), seed, allocated seconds
(exact float). The row must be verified, hash-checked and error-free. Cached rows are shown separately from measured rows, their original
CPU is charged to the logical totals, and only measured jobs plus process overhead go in the actual ledger. Cached rows cannot be re-verified
(no program stored); they carry the original run's `verified` flag. LNS is wall-limited so cached and fresh rows are independent draws from
the same procedure, not replays.

## Order, coverage and budget
`c14_order` is frozen by the manifest (0357 and 0494 first). The runner measures missing jobs one complete puzzle at a time in that order and
refuses a puzzle if ledger + its planned seconds + 20 + 120 reserve would exceed 1,800; coverage is then reported as incomplete. `plan`
estimates the full grid before any LNS. LNS runs one puzzle chunk per bench lane (`flock -n`, `taskset -c 2|3`), numba warmed on scored_0021 only.

## Frozen advance rule (the plan's, read literally)
Advance R8 as a score hypothesis only if all hold on the matched-total-CPU R-N contrast over the puzzles with complete rows: (1) sum < 0 and
wins > losses; (2) the sum without the largest win is < 0; (3) no new invalid rows for R (failed allocation, unverified output, hash mismatch).
Otherwise: if N matches R (R-N CI covers 0 and rule not met) and N-A < 0, prioritise simpler no-retry evaluation; if effects are within the
puzzle-bootstrap CI that covers 0 or the per-seed splits disagree in sign, call it inconclusive and keep the runtime result separate.
No default decision from C14.
