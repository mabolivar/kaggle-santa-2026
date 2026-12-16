# Direction review: where the remaining gap is, and what could give ≥ 20%

Date: 2026-12-16. **Status: intermediate (step 1 of 5 done).** Nothing was submitted. No public solution file or
notebook code was read; "public" numbers below are the aggregates already printed in `gap_analysis.md`.

## 1. Basis / marginal decomposition (30 split_beam test puzzles)

Script: `scripts/decompose.py` (pure Python + numpy, one process). Programs: `submissions/v16.csv` and the
`ctg="bits"` split_beam run of `split_beam.md` (raw 6,901 and + 30 s LNS 6,727; the 4 shard files only cover 26 of
the 30 ids, so the saved 30-puzzle run was used). Every program was replayed with `check_program`.

Definitions, per program (value DAG, first recipe per distinct value):

- **private cone pc(t):** the values that become dead when target t is no longer required. Private cones are
  disjoint, so `program = shared + Σ pc(t)`. A target that is itself an operand of a needed value has pc = 0.
- **shared ("basis"):** everything else, i.e. every value needed by ≥ 2 targets.
- **exact marginal m(t):** the exact minimum number of new values that derive t from W = all program values outside
  pc(t), searched exhaustively over every expression with ≤ 3 new values (all four operations, both operand
  orders). If m(t) < pc(t), the program can be shortened at once by re-deriving t.

| 30 puzzles, 907 targets | v16 | split_beam raw | split_beam + LNS |
|---|---:|---:|---:|
| instructions | 7,474 | 6,901 | 6,727 |
| distinct values (28 rebuilds in raw) | 7,474 | 6,873 | 6,727 |
| **shared (basis)** | **5,808 (77.7%)** | 3,830 (55.7%) | **3,799 (56.5%)** |
| **Σ private cones** | **1,666 (1.84 / target)** | 3,043 (3.36) | **2,928 (3.23 / target)** |
| targets with pc = 0 (used as an operand) | 374 | 182 | 169 |
| targets with pc ≥ 5 (values they hold) | 113 (795) | 289 (1,851) | 263 (1,661) |
| **proven slack Σ (pc − m) over targets with m ≤ 3** | **0** | 9 | **0** |
| instructions before the first target | 1,873 | 561 | 1,032 |
| mean / median instructions per later target | 6.4 / 4 | 7.2 / 7 | 6.5 / 5 |
| helpers reaching 1 / 2–4 / ≥ 5 nearest targets | 1,734 / 1,613 / 3,220 | 2,662 / 1,479 / 1,825 | 2,475 / 1,442 / 1,903 |
| helpers with one direct consumer | 53.8% | 54.6% | 52.3% |
| target bits per instruction | 5.74 | 6.21 | 6.38 |

On the 10 worst-excess puzzles (315 targets, 18,092 target bits; public total 2,450 from `gap_analysis.md` §2.3):

| | instructions | shared | Σ pc | pc / target | bits / instruction |
|---|---:|---:|---:|---:|---:|
| v16 | 3,548 | 2,953 | 595 | 1.89 | 5.10 |
| split_beam + LNS | 2,971 | 1,636 | 1,335 | 4.24 | 6.09 |
| public (aggregate only) | 2,450 | | | | 7.38 |

**Readings**

1. **Given the rest of the program, every target is already finished optimally up to 3 new values.** The proven
   slack is 0 in v16 and in split_beam + LNS (9 in the raw program, which LNS removes). So a per-target move of the
   kind "rebuild t from the live value set with ≤ 3 new values" has nothing left to find. That covers the user's
   move `t = b·q ± c` with q one operation from the value set. `value_lns` is doing its job.
2. **The two lineages are two different answers to the same facility-location question, and neither is the public
   one.** v16 buys a very large shared part (78%) and then pays 1.84 per target. split_beam buys a much smaller one
   (56%) and pays 3.2 per target. The 747 instructions split_beam saves are **−2,009 shared, +1,262 private**.
3. **"Shared" in v16 is mostly chains, not hubs.** 374 of 907 targets are operands of other values, and half of the
   helpers have a single consumer in all three programs. A helper is "shared" because the chain it sits on feeds a
   target that feeds another target, not because it was chosen to serve many targets.
4. **The private part cannot hold the 18% gap.** Its floor is 907 (one instruction per target). Even if every
   target with pc ≥ 5 in split_beam + LNS were finished in 4, the saving would be at most 609 (9.1%) on these 30;
   on the 10 worst puzzles the gap to public is 521 and Σ pc is 1,335.
5. **Decision.** The remaining gap is in the joint choice of the non-private values (which shared values exist and
   what each one costs), not in the last ≤ 3 instructions of a target. But it is not a clean "choose a basis,
   then price targets independently" problem either: the non-private part is 56–78% of the program and is itself
   built from chains. The useful scalar is **target bits per instruction**: 5.1 (v16) → 6.1 (split_beam) → 7.4
   (public) on the hardest puzzles. §2 gives the counting ceiling for that number.

Steps 2–5 (counting floor, planted structure, Dijkstra / A* / hyperpath assessment, ranked experiments) follow in
the next update.
