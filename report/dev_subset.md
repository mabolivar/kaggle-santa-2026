# Dev subsets for fast iteration (2026-12-17)

> **dev80 (`subsets/dev80.csv`) is the main evaluation set for every new approach.** Report results with
> `scripts/eval_dev.py` (weighted estimate of the full total, change vs v18, W/T/L, change per class) and append
> a row to the results log below. dev30 is only a quick first screen; the full 1000 puzzles are used for
> submissions.

**Why.** Earlier experiments used ad-hoc puzzle sets (30 hard ≥ 30-bit puzzles for split_beam, a different 30 for
the portfolio, 20 flagged ones for the hub fix, practice puzzles for DAgger). Those sets are biased toward hard
puzzles and their totals can't be turned into an estimate for the full 1000.

**What.** `scripts/make_dev_subset.py` builds stratified subsets of the scored puzzles:
- strata = puzzle class (rule-based classifier from `gap_analysis.md`: independent / mixed / multiplicative /
  shared / tiny; 87.5% accurate on labelled practice puzzles) × mean target size (0–20, 20–30, 30–40, 40–50,
  50+ bits): 20 non-empty strata;
- each stratum gets puzzles in proportion to its share of v18's instructions (at least 1), picked at evenly spaced
  v18-length quantiles inside the stratum;
- each puzzle has a **weight** = stratum instructions / instructions of the stratum's picks, so
  `Σ weight × length` estimates the full 1000-puzzle total.

| file | puzzles | v18 instructions | ≈ time for one 30 s/puzzle method on 4 cores |
|---|---:|---:|---:|
| `subsets/dev80.csv` | 85 | 15,018 | ≈ 11 min |
| `subsets/dev30.csv` | 37 | 5,957 | ≈ 5 min |

## Validation: does the subset reproduce full-set results?

Estimated full total from the subset vs the true full total, for methods whose full runs we have. v18 is exact by
construction (the weights come from v18), so the other rows are the real test.

| method | full | dev80 estimate | error | dev30 estimate | error | full vs v16 | dev80 vs v16 | dev30 vs v16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v16 | 160,885 | 161,187 | +0.2% | 160,837 | −0.0% | 0 | 0 | 0 |
| v14 | 165,638 | 165,704 | +0.0% | 165,247 | −0.2% | +3.0% | +2.8% | +2.7% |
| detlns_dagger (π4) | 164,583 | 165,446 | +0.5% | 164,858 | +0.2% | +2.3% | +2.6% | +2.5% |
| detlns_dagger2 (π7) | 160,961 | 161,240 | +0.2% | 160,034 | −0.6% | +0.0% | +0.0% | −0.5% |
| vr128 | 181,852 | 182,590 | +0.4% | 181,106 | −0.4% | +13.0% | +13.3% | +12.6% |
| star_match | 187,705 | 188,701 | +0.5% | 188,322 | +0.3% | +16.7% | +17.1% | +17.1% |
| mitm_fast | 192,148 | 193,180 | +0.5% | 191,586 | −0.3% | +19.4% | +19.8% | +19.1% |
| bd_search | 194,515 | 195,066 | +0.3% | 195,598 | +0.6% | +20.9% | +21.0% | +21.6% |

- dev80 estimates every full total within 0.5% and every method-vs-v16 difference within 0.4 points.
- dev30 is within 0.6% / 0.7 points; good for a first screen, but differences below ≈ 1% need dev80.

## Evaluation protocol (main set: dev80)

1. Puzzles file (once): `python scripts/eval_dev.py --write-puzzles` → `data/dev80_puzzles.csv`.
2. Run the method on it, e.g. `python scripts/solve.py --puzzles data/dev80_puzzles.csv --policies NAME
   --workers 4 --timeout T --out submissions/dev_NAME.csv`, or `scripts/improve.py --ids $(tail -n +2
   subsets/dev80.csv | cut -d, -f1) ...` for post-optimisers.
3. Score: `python scripts/eval_dev.py submissions/dev_NAME.csv` (baseline v18 by default; `--base` to change).
   Every program is replayed; missing or invalid programs count as the baseline's and are reported.
4. Compare like with like (raw constructor vs raw constructor; constructor + LNS vs baseline + the same LNS time).
   Treat differences below ≈ 0.5% of the estimate as noise unless W/T/L is lopsided.
5. Append a row to the results log. Only a method that wins on dev80 gets a full run.

## Results log (dev80, estimate of the full 1000-puzzle total)

| date | method | estimate | vs v18 | W/T/L vs v18 | note |
|---|---|---:|---:|---|---|
| 2026-12-17 | v18 (baseline) | 152,146 | 0 | — | exact by construction |
| 2026-12-17 | v16 | 161,187 | +5.94% | 0/30/55 | full: 160,885 |
| 2026-12-17 | detlns_dagger2 (π7 + 30 s LNS) | 161,240 | +5.98% | 0/6/79 | full: 160,961 |
| 2026-12-17 | split_beam portfolio, raw (learned, w16_p4, K112_b5), per-puzzle min with v18 | 151,675 | −0.31% | 12/73/0 | each setting alone +3.3% to +3.7% vs v18 (raw vs v18's LNS) |
| 2026-12-17 | same + 30 s PR/LNS on the 12 changed puzzles | 151,394 | −0.49% | 12/73/0 | control: v18 + same 30 s LNS on those 12 = 152,121 (−0.02%); net ≈ −0.47% ≈ −0.7k on the full set |
| 2026-12-17 | split_beam default, raw (rerun, all 85, `--min-bits 0`) | 162,232 | +6.63% | 0/1/84 | baseline for the oracle fixes (`report/oracle_fixes.md`) |
| 2026-12-17 | split_beam `sq=True`, raw | 161,557 | +6.19% | 10/4/71 | −0.42% vs default raw (W/T/L 42/15/28) |
| 2026-12-17 | split_beam `ladder=True`, raw | 162,071 | +6.52% | 3/1/81 | −0.10% vs default raw |
| 2026-12-17 | split_beam `sparse=4000`, raw | 162,072 | +6.52% | 4/4/77 | −0.10% vs default raw; 1.8× slower |
| 2026-12-17 | split_beam `ctg="h"`, raw | 160,822 | +5.70% | 10/7/68 | −0.87% (raw total −0.99%; ≥ 30-bit puzzles −1.05%) vs default raw (48/9/28); only variant over the 1% bar |
| 2026-12-17 | split_beam `ctg="minh"`, raw | 161,209 | +5.96% | 5/4/76 | −0.63% vs default raw |
| 2026-12-17 | split_beam `sq+ladder+h`, raw | 160,812 | +5.70% | 13/2/70 | −0.88% vs default raw; per-puzzle min with v18 −0.42%; misses the 1% bar (−0.96% raw on ≥ 30 bits) |
| 2026-12-17 | per-puzzle min(split_beam `ctg="h"` raw, v18) | 151,642 | −0.33% | 10/75/0 | 10 puzzles changed, all ≥ 30 bits |
| 2026-12-17 | same + 30 s PR/LNS on the 10 changed | 151,350 | −0.52% | 10/75/0 | control: v18 + same LNS = 152,120 (−0.02%); net ≈ −0.50% ≈ −0.75k; full run ≈ 2.5 CPU-h |

## How to use

- Run a new method on the ids in the CSV only (e.g. `scripts/improve.py --ids $(cut -d, -f1 subsets/dev80.csv | tail -n +2)`,
  or `solve.py` on a puzzles file filtered to those ids), then report `Σ weight × length` next to the same
  number for v18 (152,146 by construction) and per-stratum wins/losses.
- Compare like with like: a raw constructor against other raw constructors, a constructor + 30 s LNS against
  v18's own lineage + 30 s LNS at equal time.
- Don't tune on it and report on it: for a final claim, confirm on dev30 ∪ a fresh draw, or on the full set.

## Caveats

- Classes are predicted, not given (scored puzzles have no family label); mixed vs shared are often confused.
- The weights are fitted to v18's lengths, so a method whose gains are concentrated on puzzles where v18 is
  unusually short or long inside a stratum will be estimated less accurately.
- Validated on methods that already exist; a very different method could behave differently.
