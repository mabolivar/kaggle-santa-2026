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
- Subset (amendment before any timed run, made after review: the first draft picked both-exact IDs that U7 had
  already won, which is outcome-selected). The cap makes 37 pairs infeasible (construction alone about 1,000 CPU s
  for both arms with retries, plus at least 40 s of LNS per ID). Frozen rule:
  - allocation-stressed stratum (either arm non-exact in U7 rows): `0751` (anchor exact, U7 non-exact), `0357`,
    `0494` (anchor non-exact, U7 exact), and the cheapest both-non-exact `0968`, `0447`, `0759`;
    `0856`, `0239` (and `0446`, `0992`) are not run for construction cost;
  - both-exact stratum (28 IDs): outcome-blind, seeded shuffle `random.Random(0)` of the both-exact IDs with
    construction CPU <= 20 s and length > 10 (25 IDs), first 8 taken: `0938, 0021, 0864, 0996, 0275, 0492, 0516, 0947`.
    Their prior U7-vs-anchor physical W/T/L is 4/4/0 (stratum of 28: 13/14/1), so the sample is mildly favourable.
  - Order, strata interleaved: `0751, 0938, 0357, 0021, 0968, 0864, 0494, 0996, 0447, 0275, 0759, 0492, 0516, 0947`.
    One ID at a time (complete pairs only); stop when the whole-process CPU ledger reaches 1,600 s.
  - The subset deliberately over-represents stressed IDs (6 of 14 vs 9 of 37 in dev30): report per stratum, never as
    a dev30 estimate.
- Matched result: the matched-cost arm result is the single longer run (a fresh wall-limited run), never the best of
  it and the 10 s run.
- Ledger: whole-process `time.process_time()` per ID run (imports, numba load, warmup, builds, LNS) plus the unit
  tests and smoke run on the dev cores.
- Lanes: LNS is wall-limited, so every ID runs under `flock -n` on bench lane 2 or 3. Dev and tests on cores 0-1.
- Verified: every stored program is replayed with `verify.check_program`. Reserved IDs are never loaded.

## Frozen secondary screen (written after the main run finished, before any M12 timing)
Subcommand `m12`. IDs: the next outcome-blind both-exact IDs from the same seeded shuffle with construction CPU
<= 10 s that are not in the main subset: `scored_0618, 0930, 0578, 0136, 0134, 0461` (no result on them seen).
Arm LA: `split_beam_la.construct_la(K=128)` + squeeze + `check_program`, then 10 s `value_lns` seed 0. Incumbent
arm: verified `v18` program (path and sha256 in the manifest, read-only), `value_lns` seeds 0 and 1, each for
(LA construction CPU + 10 s) wall seconds, i.e. equal total CPU. No pool-96 retry on either side. Failures counted.
LA beats the incumbent only if its length is strictly shorter than both incumbent seeds. Budget for this screen: at
most about 400 CPU s; the ledger below includes it.
