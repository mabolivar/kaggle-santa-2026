# Dev subsets for fast iteration (2026-12-17)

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
