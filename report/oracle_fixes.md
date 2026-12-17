# Oracle fixes in split_beam (2026-12-17)

**Verdict.** Every fix does what it should on the oracle test set. On dev80 only the leftover estimate
`ctg="h"` clears the 1% bar against raw default split_beam, and only narrowly:
- on the ≥ 30-bit puzzles (where split_beam is used in v18) it is −1.05% raw (−150 of 14,226) and −0.92% weighted;
- on all 85 it is −0.99% raw (157 of 15,793, where 1% is 158).

The combination sq+ladder+h is no better: −0.96% / −0.92%.

h + 30 s LNS on the 10 dev80 puzzles where it beats v18 gives **151,350 (−0.52% vs v18)**. An equal-time v18 LNS
control on the same puzzles gives 152,120 (−0.02%). The net is ≈ −0.50%, about −0.75k on the full set: the same size
as the dropped portfolio (−0.49%), but at about a quarter of the CPU.

Code: `src/santa/split_beam.py`. The options are all off by default, and default split_beam is byte-identical:
the lengths on 5 dev80 puzzles were re-checked against the pre-change run. The tests are in
`scripts/oracle_tests.py --opts '...'`, which adds a `built` column (instructions actually materialised) and an
`h_st` column (the radix oracle in the form split_beam can afford).

| option | fix | what it does |
|---|---|---|
| `sq=True` | (a) | Squares y·y of E1 values join E2 at cost 2. `expand` gets square children r ≈ a·a, for a ∈ M near isqrt(r). A factor shared by A and B is charged once: when A == B, or when A is the E1 operand of B's E2 recipe. `step_cost` uses the same rule. |
| `ladder=True` | (b) | Squaring ladders of the starts (s², s⁴, s⁸ … ≤ limit) join M and the product factors A, at cost = the number of squarings needed. They are materialised only when a plan uses them, so they take no K slots and cost nothing unused. |
| `ctg="h"` / `"minh"` | (c) | The leftover estimate is the radix oracle h(r), or min(h(r), bits(r)/β), in place of bits(r)/β. The oracle is one `DistanceOracle` per puzzle built from the starts, with pool V as the available values and one batched `many()` per beam layer. |
| `sparse=4000` | (d) | While \|M\| ≤ 4000, product factors A range over all of M (not only V ∪ E1). The recursive split is tried at every residual, and its factors are ranked by near-divisibility of r. |

Use: `solve(p, sq=True, ladder=True, ctg="h")`, or
`scripts/run_split_beam.py --ctg h --kw 'sq=True,ladder=True'`.

## 1. Oracle tests (`--n 25 --seed 0`; L = witness length; "split" = planned cost, "built" = materialised)

**Sparse pool: only the 3 starts, as for a puzzle's first target.** Each cell is % ≤ L / mean planned cost.

| family | L | default | sq | ladder | sparse | h | minh | sq+ladder+h | sq+ladder+sparse+h |
|---|---:|---|---|---|---|---|---|---|---|
| prod | 2 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 |
| square | 3.3 | 0% / 12.20 | **100% / 3.32** | **100% / 3.32** | 0% / 5.32 | 0% / 10.92 | 0% / 12.12 | 100% / 3.32 | **100% / 3.32** |
| bal2 | 6 | 8% / 11.75 | 16% / 10.28 | 8% / 11.75 | **92% / 6.16** | 8% / 10.72 | 8% / 11.67 | 20% / 9.72 | **96% / 6.04** |
| bal3 | 10 | 0% / 26.81 (4 fail) | 0% / 25.61 (2 fail) | 0% / 25.70 (5 fail) | **40% / 16.58** (1 fail) | 0% / 23.13 (2 fail) | 0% / 26.00 (3 fail) | 0% / 21.36 (0 fail) | 32% / 16.52 (0 fail) |
| horner | 14 | 4% / 26.04 | 4% / 23.92 | 0% / 23.16 | 4% / 20.92 | 4% / 24.36 | 4% / 25.80 | 0% / 20.52 | 4% / 19.92 |
| shared | 8 | 92% / 7.48 | 92% / 7.24 | 92% / 7.48 | 92% / 7.56 | 92% / 7.48 | 92% / 7.48 | 92% / 7.28 | 92% / 7.32 |
| rank agreement | | 0.64 | 0.71 | 0.71 | 0.91 | 0.65 | 0.64 | 0.72 | **0.94** |
| s/case | | 0.02 | 0.02 | 0.02 | 0.2 | 0.05 | 0.05 | 0.05 | 0.3 |

**Rich pool: +60 unrelated values up to 2^24 (`--extra 60`), as for a puzzle in progress.** `sparse` is inactive
here (|M| > 4000).

| family | L | default | sq | ladder | h | minh | sq+ladder+(sparse)+h |
|---|---:|---|---|---|---|---|---|
| prod | 2 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 | 100% / 2.00 |
| square | 3.4 | 0% / 6.72 | **100% / 3.40** | 96% / 3.44 | 0% / 6.28 | 0% / 6.44 | **100% / 3.40** |
| bal2 | 6 | 36% / 8.04 | 40% / 7.52 | 36% / 8.04 | 48% / 6.68 | 44% / 7.92 | **52% / 6.44** |
| bal3 | 10 | 60% / 10.08 | 60% / 10.28 | 60% / 10.08 | **92% / 8.52** | 68% / 9.48 | 88% / 8.56 |
| horner | 12 | 64% / 11.16 | 72% / 10.84 | 64% / 11.16 | **96% / 9.48** | 76% / 10.88 | **96% / 9.48** |
| shared | 8 | 32% / 11.28 | 44% / 9.68 | 32% / 11.28 | 40% / 9.04 | 36% / 10.36 | **52% / 8.44** |
| rank agreement | | 0.77 | 0.81 | 0.83 | 0.81 | 0.79 | **0.86** |
| s/case | | 0.08 | 0.08 | 0.08 | 0.6 | 0.6 | 0.6 |

- The pricing stays honest: `built` ≤ planned in every run. For example, the combination's square rows build
  exactly 3.32 / 3.40.
- The affordable radix oracle (`h_st`: table from the starts, pool passed as available values) ranks at 0.86 in the
  rich pool, against 0.90 for the oracle built from the whole pool. In the sparse pool both score 0.70.
- **Every targeted failure is fixed on the tests:**
  - squaring: 0% → 100%;
  - sparse balanced recursion: bal2 8% → 96%, bal3 0% → 32–40%, with no more "no plan" cases;
  - rich-pool radix and two-level cases with h: bal3 60% → 92%, horner 64% → 96%;
  - rank agreement: 0.64 → 0.94 (sparse) and 0.77 → 0.86 (rich).

## 2. dev80 (85 puzzles, raw split_beam, `--lns 0 --min-bits 0`, same code and settings; 2 processes)

Baseline: default split_beam raw, rerun on all 85 dev80 puzzles. It totals 15,793 raw, with a weighted estimate of
162,232, which is +6.63% vs v18 (152,146). v18 already contains default split_beam + 30 s LNS. The run had no
errors or timeouts in any variant.

| variant | raw total | vs default raw | weighted estimate | vs default est. | W/T/L vs default | s/puzzle (default 9.9) | per-puzzle min with v18 (est., vs v18) |
|---|---:|---:|---:|---:|---|---:|---:|
| default | 15,793 | 0 | 162,232 | 0 | — | 9.9 | 152,146 (0) |
| sq | 15,714 | −0.50% | 161,557 | −0.42% | 42/15/28 | 9.1 | 151,816 (−0.22%) |
| ladder | 15,757 | −0.23% | 162,071 | −0.10% | 20/46/19 | 9.0 | 152,000 (−0.10%) |
| sparse=4000 | 15,774 | −0.12% | 162,072 | −0.10% | 34/18/33 | 17.8 | 151,891 (−0.17%) |
| **ctg=h** | **15,636** | **−0.99%** | 160,822 | **−0.87%** | **48/9/28** | 10.8 | 151,642 (−0.33%) |
| ctg=minh | 15,676 | −0.74% | 161,209 | −0.63% | 42/12/31 | 10.9 | 151,813 (−0.22%) |
| sq+ladder+h (combination) | 15,647 | −0.92% | 160,812 | −0.88% | 43/9/33 | 11.1 | 151,509 (−0.42%) |

How the combination was chosen: from the single-option results, take the three that help (sq, ladder, h) and
leave out sparse (neutral and 1.8× slower). It was the only combination run on dev80.

**Restricted to the 67 puzzles with mean target bits ≥ 30** (the `run_split_beam.py` default, and where v18 uses
split_beam), vs default raw on the same puzzles:

| variant | raw | vs default | weighted vs default | W/T/L |
|---|---:|---:|---:|---|
| sq | 14,153 | −0.51% | −0.47% | 36/8/23 |
| ladder | 14,190 | −0.25% | −0.20% | 17/34/16 |
| sparse | 14,218 | −0.06% | +0.03% | 27/9/31 |
| **h** | **14,076** | **−1.05%** | −0.92% | 39/5/23 |
| minh | 14,111 | −0.81% | −0.73% | 36/5/26 |
| sq+ladder+h | 14,090 | −0.96% | −0.85% | 35/6/26 |

**Kill criterion** (≥ 1% vs raw default, raw total or weighted):
- `ctg=h` passes on the ≥ 30-bit cut (−1.05% raw), only just, and misses by 1 instruction on all 85.
- Everything else fails, the combination included. It is no better than h alone: the oracle-test gains from sq
  and ladder add almost nothing on real puzzles.
- So the LNS stage was run for h only. No per-puzzle min across variants was used; that would be a portfolio.

**LNS stage (h)**, run the same way as the portfolio row:
- Take the per-puzzle min of h raw and v18. h is shorter on 10 puzzles, all ≥ 30 bits, by 69 instructions.
- On those 10 ids, run `scripts/improve.py --time 30 --workers 1`. Inputs: the min, v18 and h raw.
- In parallel, as the control: the same command with v18 as the only input. Both had one worker at the same load.

| dev80 | estimate | vs v18 | W/T/L vs v18 |
|---|---:|---:|---|
| v18 | 152,146 | 0 | — |
| per-puzzle min(h raw, v18) | 151,642 | −0.33% | 10/75/0 |
| **same + 30 s PR/LNS on the 10 changed** | **151,350** | **−0.52%** | 10/75/0 |
| control: v18 + same 30 s LNS on those 10 | 152,120 | −0.02% | 3/82/0 |

The net effect is ≈ −0.50% of the estimate, ≈ −0.75k on 152,146. The gain is mostly in the independent class
(−1.2%).

## 3. Reading

- **The tests are fixed, the puzzles barely move.**
  - The oracle tests isolate structures (s⁴ ± c, two-level balanced products from 3 starts). Real dev80 puzzles
    rarely hinge on them.
  - Our estimates, not measured: squaring should matter only for the few targets near a power. The sparse-pool
    situation should last for only the first 1–2 targets of a puzzle, since |M| exceeds 4000 once about 10 values
    are held.
  - The order of magnitude of the dev80 changes (−0.1% to −1%) matches the oracle-test families that also occur
    in rich pools, namely horner and bal3. Those are the families where h helps.
- **The leftover estimate is the only lever of the four with a consistent effect** (h: 48 wins, 28 losses). It
  helps most on the independent class (+2.3% → +0.7% vs v18). It is now a cheap, verified option. It took about +9% time, but this is soft: the default ran 4 processes at
  once and the variants ran 2.
- **v18 is far ahead of raw split_beam on dev80** (+6.6%). Raw improvements of about 1% close little of that gap,
  because v18's LNS and its other lineages already cover those puzzles.
- **Not tried:**
  - h as a beam guide together with a wider beam (h may need more width to pay off);
  - retuning β, which is calibrated for bits;
  - look-ahead across targets with the improved pricing (HANDOFF idea 2), which is what the oracle fixes were
    meant to enable.

## Full run (not started)

```bash
export NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1      # k = 0, 1 (2 processes)
python scripts/run_split_beam.py --ref submissions/v18.csv --lns 0 --ctg h --shard $k/2 --out submissions/sb_h_s$k.csv
python scripts/run_split_beam.py --ref submissions/v18.csv --merge 'submissions/sb_h_s*.csv.jsonl' --out submissions/sb_h.csv
python scripts/merge_min.py submissions/v19_pre.csv submissions/v18.csv submissions/sb_h.csv
python scripts/improve.py --inputs submissions/v19_pre.csv submissions/v18.csv submissions/sb_h.csv \
    --ids <changed ids> --time 30 --workers 2 --out submissions/v19.csv
```

Cost estimate:
- raw: 634 puzzles × ≈ 11 s ≈ 1.9 CPU-h, about 1 h on 2 processes;
- LNS: about 12% of puzzles change (10 of 85 on dev80), so ≈ 75 × 30 s ≈ 0.6 CPU-h;
- total ≈ 2.5 CPU-h, for an expected ≈ −0.7k (to ≈ 151.4k).

## Reproduce

```bash
export NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/oracle_tests.py --n 25 --seed 0 --opts 'sq=1,ladder=1,sparse=4000,ctg="h"'          # sparse pool
python scripts/oracle_tests.py --n 25 --seed 0 --extra 60 --opts 'sq=1,ladder=1,ctg="h"'           # rich pool
# dev80 raw, one variant in 2 shards (k = 0, 1), then merge and score:
python scripts/run_split_beam.py --puzzles data/dev80_puzzles.csv --ref submissions/v18.csv --lns 0 --min-bits 0 \
    --ctg h --kw 'sq=True,ladder=True' --shard $k/2 --out submissions/ofix/combo_s$k.csv
python scripts/run_split_beam.py --puzzles data/dev80_puzzles.csv --ref submissions/v18.csv --min-bits 0 \
    --merge 'submissions/ofix/combo_s*.csv.jsonl' --out submissions/ofix/combo.csv
python scripts/eval_dev.py submissions/ofix/combo.csv                                     # vs v18
python scripts/eval_dev.py submissions/ofix/combo.csv --base submissions/ofix/default.csv  # vs default raw
```

The outputs are in `submissions/ofix/` (gitignored). They are not in the artifacts tarball.
