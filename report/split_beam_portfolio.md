# split_beam settings portfolio (direction_review experiment 1)

Raw construction only (no LNS), K = (128, 96) unless stated, all programs verified with `check_program`.
Code: `scripts/portfolio_eval.py` (runs one setting), `scripts/portfolio_analyze.py` (table, min, greedy), per-puzzle
logs in `report/portfolio_runs/*.jsonl`. `split_beam.construct/solve` got one optional parameter `seed` (default
None = unchanged behaviour): with a seed the next target is drawn at random among those priced within 1 instruction of
the cheapest instead of the cheapest.

**Test set.** The original 30 ids were not saved, so this is a new set of 30 scored puzzles: the 9 ids named in
`split_beam.md` (0051, 0218, 0321, 0263, 0729, 0982, 0094, 0553, 0436) plus a seeded random 7 / 7 / 7 from the
[30,40) / [40,50) / [50,70) mean-bit bins. Default raw total here is 7,143 (not 6,901). Two workers, machine load ~4,
so s/puzzle is inflated.

## Per-setting results

| setting | total | vs default | W/L vs default | s/puzzle |
|---|---:|---:|---:|---:|
| default (K 128/96, w8, pw2, beta 7) | 7,143 | | | 25.6 |
| w16_p4 (width 16, pwidth 4) | 7,041 | -1.4% | 21/6 | 28.1 |
| learned (ctg="learned") | 7,067 | -1.1% | 19/9 | 39.7 |
| K112_b5 (K 112/96, beta 5) | 7,095 | -0.7% | 15/12 | 17.6 |
| w4_p1 (width 4, pwidth 1) | 7,139 | -0.1% | 14/13 | 21.8 |
| K160 (K 160/96) | 7,250 | +1.5% | 8/15 | 41.0 |
| K96 (K 96 only) | 7,298 | +2.2% | 1/23 | 16.5 |
| seed2 (random target order) | 7,285 | +2.0% | 9/21 | 29.5 |
| seed1 | 7,329 | +2.6% | 6/23 | 24.5 |
| beta10 | 7,452 | +4.3% | 2/27 | 25.7 |

Per-puzzle minimum over all 10 runs: **6,926 = -3.04%** (default is the best on only 2 of 30 puzzles).
Kill criterion (< 2% for 8 settings): not triggered, but only by about one point.

Greedy selection (each step adds the setting that lowers the per-puzzle minimum most):

| portfolio | min total | vs default alone |
|---|---:|---:|
| default | 7,143 | |
| + learned | 7,009 | -1.88% |
| + w16_p4 | 6,960 | -2.56% |
| + K112_b5 | 6,940 | -2.84% |
| + w4_p1 | ~6,930 | ~-3.0% |
| + K160 / seeds / beta10 | 6,926 | -3.04% |

## Reading

- The minimum is about -2.6% with three lineages plus default, -3.0% with ten. The curve flattens after 4.
- Random target order (seed) and beta 10 are strictly worse and add almost nothing; K = 96 / 160 are worse as single
  runs. The useful extras are the ones that are individually no worse than default: wider beam, learned cost-to-go, K 112 + beta 5.
- Caveats. (1) The portfolio is selected on the same 30 puzzles, so the minimum is optimistic (selection of 3 out of 9
  on 30 noisy draws). (2) This is raw. v18 already has LNS applied (~2.5% on raw), and the per-puzzle spread between
  lineages probably shrinks after LNS, so -2.5% raw likely becomes -1% to -2% against v18 on the >=30-bit puzzles
  (their v16 lineage total is ~132k, so ~ -1.3k to -2.6k on the 152,146 total). New lineages need the same 30 s LNS to be compared fairly.
  (3) The 30 are skewed toward hard (50+ bit) puzzles, where lineage variance is highest.

## Full-run proposal (not launched)

Chosen: `learned`, `w16_p4`, `K112_b5` (default raw already exists; v18 holds default + LNS).
`scripts/run_split_beam.py` got `--kw` (extra `solve()` kwargs, default empty = unchanged).

```
export NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1
for k in 0 1 2 3; do   # one process per shard; use as many as CPUs free
  python scripts/run_split_beam.py --lns 0 --ctg learned --shard $k/4 --out submissions/sb_learned_s$k.csv &
  # later:
  # python scripts/run_split_beam.py --lns 0 --kw 'width=16,pwidth=4' --shard $k/4 --out submissions/sb_w16_s$k.csv
  # python scripts/run_split_beam.py --lns 0 --kw 'K=(112,96),beta=5.0' --shard $k/4 --out submissions/sb_k112_s$k.csv
done
python scripts/run_split_beam.py --merge 'submissions/sb_learned_s*.csv.jsonl' --out submissions/sb_learned.csv
```

Then per-puzzle min against v18 and a 30 s LNS on the winners only.

Expected CPU: mean s/puzzle on this (hard-skewed, loaded) set is 28 + 40 + 18 = 86 s for the three; x 634 puzzles
= ~15 CPU-h, probably ~10 CPU-h on the real 634 mix (30-50-bit puzzles are cheaper and the machine would not be at load 4).
On 2 workers that is 5-8 h wall; on 4 workers 2.5-4 h. LNS on winners adds ~0.5 CPU-h per 60 puzzles.
