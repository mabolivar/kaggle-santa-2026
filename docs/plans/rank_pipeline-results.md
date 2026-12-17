# C: conditional width retry followed by identical LNS (stem `rank_pipeline`)

Manifest hash `a7aa78d8eb7b4b19`. Base solver `2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e`. Branch `pilot/c-pipeline`.
**Status: protocol frozen before any timed run (this section); results are appended below.**

## Frozen protocol (committed before timing)
- Arms: anchor = `construct_alt` nalt=1 (== `split_beam.construct`), U7 = `construct_alt` nalt=8 exact window=3,
  both pool 128 via `rank_baseline.run_control`. Pool 96 is built for an arm only if its 128 allocation is not an
  exact fit (or fails); the shorter valid program is kept, ties keep 128. Independent per arm. Charge every build.
- LNS: `value_lns.improve`, 10 s, seeds 0 and 1, identical on both arms, started from the exact selected program
  (entering sha logged and asserted equal to the selected sha). Construction is deterministic, so it is run once
  per (ID, arm) and its CPU is charged to each seed's row. Seed order alternates across seeds.
- Equal-total-cost comparison (rule frozen here): per ID, the arm with the lower construction CPU (all builds) gets
  extra LNS time equal to the other arm's construction CPU minus its own, capped at 30 s (so LNS = 10 s + diff).
  The costlier arm keeps its 10 s result. Identical-LNS and equal-total-cost results are reported separately.
- `both` (always build 96) is a separate control and is NOT run in this pilot (budget); R1 holds it for practice.
- Subset (cap makes 37 pairs infeasible: construction alone about 1,000 CPU s for both arms with retries, plus
  at least 40 s of LNS per ID). Frozen order, stratified by U7 exact-fit status of anchor / U7 arm from
  `pulse_sbalt-data/rows_noprog.jsonl` (strata interleaved; allocation-stressed IDs first):
  `scored_0751` (anchor exact, U7 non-exact), `0357` (anchor non-exact, U7 exact), `0968`, `0494` (anchor non-exact,
  U7 exact), `0447`, `0276`, `0446`, `0618`, `0759`, `0938`, `0992`, `0516`, `0517`, `0909`, `0136`, `0996`, `0255`.
  `scored_0856` and `scored_0239` are excluded for construction cost (about 75 s and 64 s for one build pair).
  Run in this order, one ID at a time (complete pairs only), stop when the CPU ledger reaches about 1,600 s; the
  completed prefix is the denominator and the rest is reported as not run.
- Lanes: LNS is wall-limited, so every ID runs under `flock -n` on bench lane 2 or 3. Dev and tests on cores 0-1.
- Verified: every stored program is replayed with `verify.check_program`. Reserved IDs are never loaded.
