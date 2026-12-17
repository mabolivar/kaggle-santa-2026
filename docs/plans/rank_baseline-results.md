# R1 baseline controls (rank_baseline)

Branch `rank/r1-baseline` (base R0 commit f9855ad, solver 27d340a). Manifest hash `5748e84942a8603d`.
Pilot: 36 practice puzzles (24 train + 12 val). No scored puzzles, no Kaggle, no core file changed,
`dagger_weights.json` untouched (`write_weights` refuses that path).

## Reproduce
```
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
python3 -m pytest tests/test_rank_baseline.py            # pair math, pi7 explicit load, controls, collection
python3 scripts/rank_baseline.py smoke                    # seconds
L="flock -n /home/user/wt2/bench2.lock taskset -c 2 python3 scripts/rank_baseline.py"
$L run --arm anchor --K 128 ; $L run --arm exact --K 128                # timed
$L run --arm anchor --K 96 --only-nonexact ; $L run --arm exact --K 96 --only-nonexact   # cond96 retry
$L extra                                                  # extra-compute anchor (U7 control-extra order)
$L run --arm anchor --K 96 ; $L run --arm exact --K 96    # `both` (96 always)
python3 scripts/rank_baseline.py export                   # replays every program, writes controls + sha256
python3 scripts/rank_baseline.py report                   # tables below
taskset -c 0-1 python3 scripts/rank_baseline.py states    # untimed deterministic state collector
python3 scripts/rank_baseline.py pi7 --instrument         # timed pi7 (not run, see below)
```
Control definitions: anchor = `split_beam.construct(K)` (== `construct_alt nalt=1`, tested in R0);
exact = `construct_alt(K, nalt=8, mode="exact", window=3)` (200k node cap); CPU = process time of build + squeeze +
`check_program`. `cond96` = 96 only after a non-exact 128 squeeze, applied to BOTH arms, charging both builds;
`both` = 96 always, charged; `extra` (anchor only) = 128, the 96 run, plus 112 where the CPU rule allowed,
stopping once cumulative CPU reached the exact arm's cond96 CPU on that puzzle (see caveat).
Locked timed runs were chunked and used non-blocking lane acquisition.

## Data (sha256)
- `docs/plans/rank_baseline-data/rank_baseline_controls_v1.jsonl` 1ac1024b1adac5f8bd185a167d5dd2737aeb8c269e415a3bb36202fb21840f05
  (copy also at `/home/user/wt2/exchange/`; 252 rows = arm x rule x puzzle; fields: arm, rule, K_path, K_used, virtual,
  physical, exact_fit, cpu_build, cpu_squeeze, cpu, program_sha, verified). 0 replay failures.
- `states.jsonl` 6783c832... (hooked anchor run, 144 sampled states with recipes). `pi7_untimed.jsonl` f2af05c5...
- Full programs: gitignored `submissions/rank_baseline/rows_*.jsonl`.

## Results (36 puzzles, all programs re-verified; 0 invalid, 0 missing)
| arm/rule | virtual | physical | alloc loss | CPU s |
|---|---:|---:|---:|---:|
| anchor k128 | 6428 | 6450 | 22 | 401 |
| anchor cond96 | 6447 | 6447 | 0 | 410 |
| anchor extra | 6433 | 6433 | 0 | 631 |
| anchor both | 6446 | 6446 | 0 | 603 |
| exact k128 | 6436 | 6527 | 91 | 482 |
| exact cond96 | 6457 | 6456 | -1 | 513 |
| exact both | 6454 | 6453 | -1 | 762 |

(virtual of a retried row is the virtual length of the program that entered, i.e. the 96 build; hence the sums rise.)

Paired on physical length (negative = first arm shorter), bootstrap over puzzles (2000, seed 0):
| comparison | dPhysical | W/T/L | 95% CI | largest win / loss | drop best win | dCPU s |
|---|---:|---|---|---|---:|---:|
| exact - anchor, k128 | +77 | 11/15/10 | [-9, +230] | 0149 -7 / 0135 +65 | +84 | +82 |
| exact - anchor, cond96 | +9 | 12/14/10 | [-31, +45] | 0113 -10 / 0106 +9 | +19 | +103 |
| exact - anchor, both | +7 | 12/14/10 | [-32, +47] | 0113 -10 / 0106 +9 | +17 | +159 |
| anchor extra - anchor cond96 | -14 | 2/34/0 | [-40, 0] | 0113 -13 / none | -1 | +222 |
| exact cond96 - anchor extra | +23 | 11/13/12 | [-10, +56] | 0149 -7 / 0106 +9 | +30 | -119 |

Strongest control for R6 validation: by physical sum `anchor/extra` (6433, 631 s) and `anchor/k128` (6450, 401 s) is the cheapest. Compare R6 against the strongest control
at matched CPU (anchor cond96 at ~410 s or anchor extra at ~631 s), not against exact.

Findings:
- On this pilot the U7 exact arm does NOT reproduce the dev30 gain: virtual writes are +8 higher (6436 vs 6428) and
  the physical sum is +77 at k128, driven by one puzzle (practice_0135: 308 virtual, 378 physical, a non-exact
  squeeze; anchor was exact). With cond96 on both arms the gap is +9 (CI includes 0), at +25% CPU. This is a negative
  result for exact selection at pilot scale; pilot is small (36, mostly different puzzles from dev30), so no
  competition-level claim. The U7 caveat (raw savings eaten by allocation) shows up again: exact alloc loss 91 vs 22.
- Extra compute helps the anchor more than exact helps: pool-96 (and 112 on 3) picks up -14 on two puzzles
  (0113, one other) at +222 s.
- Largest effects come from non-exact squeezes: 0113 non-exact in both arms; 0135 non-exact only for exact.

## Correctness
- Hooked state collector vs unmodified `construct`: identical ordered definitions on 36/36.
- Collector vs coordinator `r0_states.jsonl`: D, indices, 144 state hashes, virtual, physical match on 36/36.
  Anchor control virtual/physical match r0 on 36/36. No mismatch; comparative claims are not blocked.
- Tests: zero correction recovers base order; swap pair + sign preserves loss; `dagger.fit` solution minimises
  `pair_loss`; toy pair favours lower cost; weights writer refuses packaged file; `solve_vr` with zero weights equals
  the base policy; instrumented (trace) pi7 run equals plain run program-for-program. 16 tests pass (with R0's).

## pi7 reproduction (inference only)
`dagger.load_pol(name="pi7")` explicitly (default `selected` is pi4). Settings: widths (128, 96) via `dagger.solve_vr`,
alpha 1.5, M 10, gate 0, mu 0, lambda 0.3, n=2237 records. On the 12 pilot val puzzles (untimed, dev core, CPU about
60 s, not charged to the pilot budget): physical lengths equal the recorded `val_r6_a1.5.json` on 12/12 puzzles
(sum 2242) and the instrumented run equals the plain run on 12/12. For reference on the same 12 puzzles anchor cond96
is 2176 and exact cond96 2161 (pi7 uses the older learned_v2 constructor, not split_beam; not a matched comparison,
CPU not measured on a lane). Validation puzzles were used to select pi7's alpha (and pi7's training pool excluded
val), so pi7 val numbers are not clean; the pilot train puzzles were part of its DAgger training pool (leakage).
No timed pi7 run was done (budget) and `scripts/rank_baseline.py pi7` is ready for it.

## Missing training provenance (historical weights not recoverable from the repo)
- `r0.pkl`..`r5.pkl` (D0..D5 states) and logs are not checked in (report/dagger.md names them as scratch).
- Scripts hardcode `/home/user/kaggle-santa-2026` and a scratch output dir (`val.py`); round-by-round collection
  commands (`part/nparts`, `nroot/nrand/kmax/kx/H`, puzzle specs) exist only in report prose for rounds 4-6.
- `train.py` writes into the packaged `dagger_weights.json` (overwrite risk); lam/wA are recorded per entry but
  the data hash is not. pi7 `n=2237` vs report "1,834 B states" (A-labelled records included?) is unexplained.
- Rounds use LNS-seeded A labels (D0-D2) whose LNS seeds/time cannot be replayed exactly (wall-clock limited).
Inference is reproducible (above); retraining is only approximately reproducible with `rank_baseline.collect_puzzle`
(mirrors collect2.py, JSONL, deterministic rng per puzzle) and `fit_records` -> new weights file. `fit-smoke` is
provided; it was not run on the lanes.

## Budget and coverage
Timed CPU: 26.4 of 30 min (anchor 613 s incl. 96 runs, exact 762 s, extras 209 s). pi7 timed run and the LNS arm
were not done. The extra-compute arm is weak: the CPU rule ended almost immediately because exact cond96 CPU is only
about 1.25x anchor (K=96 consumed the allowance on most puzzles), so extras are mostly the pool-96 run plus 112 on
3 puzzles; seeds 1-3 and 144 were never reached. A fair extra-compute control at exact's CPU is therefore
approximately the anchor "both" row.

## Gate
Not a teacher; no Teacher-to-R6 gate. It provides the matched controls: strongest practical control = anchor cond96
(cheapest at its CPU) and anchor extra/both at higher CPU. A baseline mismatch: none.
