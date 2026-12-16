# Gap analysis of v16 (160,885): where the instructions go

Date: 2026-12-16. Subject: `submissions/v16.csv` = 160,885. Every program was replayed with
`santa.verify.check_program`. Scripts are in the scratchpad (`gap/feat.py`, `gap/cls.py`, `gap/replay.py`,
`gap/table.py`). Nothing was submitted.

**About the reference column.** "Public ref" is the per-puzzle length in the 124,833 public merge that was already
decoded to the scratchpad for `public_notebooks.md` §2. The same ground rule applies here: it is used **only** for
per-puzzle lengths and aggregate structure counts. No program, recipe or value was taken from it, and it is not in
the repository. Every table also has a column that doesn't depend on it (the lower bound). If you don't want to use
this reference, drop the "public" columns.

## 1. Per-puzzle bounds, classes and the excess table

**Lower bound (LB), per puzzle.** Let L(t) be the earliest instruction index at which target t can appear. L(t) is
the larger of two quantities:

- **depth:** 1 if t ∈ S∘S (S = starts), 2 if t is reachable in two steps (checked exactly by inverting `t = x∘s` and
  `t = x∘x` against S∘S), else 3;
- **growth:** the first k with f(k) ≥ t, where f(0) = max start and f(k+1) = min(limit, max(f², 2f)).

Then LB = max over ℓ of (ℓ − 1 + #{t : L(t) ≥ ℓ}). Over the set this gives **28,905**, against the trivial 26,898 and
29,703 proven in public. Squaring reaches 10^18 in about 6 steps, so this bound stays close to the trivial one. It
says nothing about how hard a target is beyond the first few instructions. **v16 − LB (132k) mostly measures how
loose the bound is.** The gap you can act on is v16 − public ref (36,052).

**Classes.** Scored puzzles have no family label, so I fitted a rule-based classifier on the 200 labelled practice
puzzles. Accuracy is 87.5%: `independent` and `tiny` are 100%; the errors are mixed↔shared and shared→multiplicative.
It uses these features:

- log2 spread of the targets: `independent` < 4.5 bits, every other family > 5;
- the fraction of targets that are exact multiples of another target or start;
- the fraction of targets with `t = k·u ± r`, where k ≤ 64 and |r| < 2^16;
- near pairs;
- the mean bit length of the targets.

Predicted counts on the scored set: shared 329, independent 241, multiplicative 220, mixed 194, tiny 16.

| class | n | v16 | LB | v16 − LB | public ref | v16 − public | share of gap | v16/LB | v16/public | instr/target v16 | public |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| independent | 241 | 57,045 | 7,190 | 49,855 | 43,643 | 13,402 | 37.2% | 7.93 | 1.307 | 8.50 | 6.51 |
| mixed | 194 | 34,921 | 5,519 | 29,402 | 26,785 | 8,136 | 22.6% | 6.33 | 1.304 | 6.82 | 5.23 |
| multiplicative | 220 | 21,690 | 6,625 | 15,065 | 18,834 | 2,856 | 7.9% | 3.27 | 1.152 | 3.51 | 3.04 |
| shared | 329 | 47,172 | 9,517 | 37,655 | 35,514 | 11,658 | 32.3% | 4.96 | 1.328 | 5.34 | 4.02 |
| tiny | 16 | 57 | 54 | 3 | 57 | 0 | 0.0% | 1.06 | 1.000 | 1.39 | 1.39 |
| **all** | 1000 | 160,885 | 28,905 | 131,980 | 124,833 | 36,052 | 100.0% | 5.57 | 1.289 | 5.98 | 4.64 |

| mean target bits | n | v16 | LB | v16 − LB | public ref | v16 − public | share of gap | v16/LB | v16/public | instr/target v16 | public |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [0, 10) | 16 | 57 | 54 | 3 | 57 | 0 | 0.0% | 1.06 | 1.000 | 1.39 | 1.39 |
| [10, 20) | 110 | 4,827 | 1,931 | 2,896 | 4,574 | 253 | 0.7% | 2.50 | 1.055 | 2.81 | 2.67 |
| [20, 30) | 232 | 22,538 | 6,448 | 16,090 | 19,397 | 3,141 | 8.7% | 3.50 | 1.162 | 3.77 | 3.24 |
| [30, 40) | 291 | 47,520 | 9,200 | 38,320 | 37,888 | 9,632 | 26.7% | 5.17 | 1.254 | 5.51 | 4.40 |
| [40, 50) | 231 | 49,341 | 7,413 | 41,928 | 36,699 | 12,642 | 35.1% | 6.66 | 1.344 | 7.12 | 5.29 |
| [50, 70) | 120 | 36,602 | 3,859 | 32,743 | 26,218 | 10,384 | 28.8% | 9.48 | 1.396 | 10.15 | 7.27 |

| public length | n | v16 | LB | v16 − LB | public ref | v16 − public | share of gap | v16/LB | v16/public | instr/target v16 | public |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [0, 20) | 24 | 199 | 121 | 78 | 197 | 2 | 0.0% | 1.64 | 1.010 | 2.12 | 2.10 |
| [20, 60) | 112 | 3,477 | 1,307 | 2,170 | 3,306 | 171 | 0.5% | 2.66 | 1.052 | 3.21 | 3.05 |
| [60, 100) | 185 | 18,818 | 5,624 | 13,194 | 16,181 | 2,637 | 7.3% | 3.35 | 1.163 | 3.58 | 3.08 |
| [100, 150) | 337 | 51,114 | 10,864 | 40,250 | 39,350 | 11,764 | 32.6% | 4.70 | 1.299 | 5.02 | 3.87 |
| [150, 200) | 212 | 47,580 | 6,771 | 40,809 | 36,657 | 10,923 | 30.3% | 7.03 | 1.298 | 7.51 | 5.79 |
| [200, 1000) | 130 | 39,697 | 4,218 | 35,479 | 29,142 | 10,555 | 29.3% | 9.41 | 1.362 | 10.04 | 7.37 |

| class × bits | n | v16 | LB | v16 − LB | public ref | v16 − public | share of gap | v16/LB | v16/public | instr/target v16 | public |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| independent [30, 40) | 85 | 16,135 | 2,611 | 13,524 | 13,127 | 3,008 | 8.3% | 6.18 | 1.229 | 6.61 | 5.38 |
| independent [40, 50) | 73 | 19,542 | 2,347 | 17,195 | 14,978 | 4,564 | 12.7% | 8.33 | 1.305 | 8.88 | 6.81 |
| independent [50, 70) | 59 | 20,048 | 1,878 | 18,170 | 14,360 | 5,688 | 15.8% | 10.68 | 1.396 | 11.39 | 8.16 |
| mixed [30, 40) | 66 | 11,078 | 2,079 | 8,999 | 8,943 | 2,135 | 5.9% | 5.33 | 1.239 | 5.69 | 4.59 |
| mixed [40, 50) | 54 | 11,716 | 1,718 | 9,998 | 8,870 | 2,846 | 7.9% | 6.82 | 1.321 | 7.29 | 5.52 |
| mixed [50, 70) | 40 | 10,885 | 1,298 | 9,587 | 7,831 | 3,054 | 8.5% | 8.39 | 1.390 | 8.99 | 6.47 |
| multiplicative [10, 20) | 42 | 2,834 | 1,145 | 1,689 | 2,661 | 173 | 0.5% | 2.48 | 1.065 | 2.66 | 2.50 |
| multiplicative [20, 30) | 167 | 17,470 | 5,117 | 12,353 | 15,094 | 2,376 | 6.6% | 3.41 | 1.157 | 3.65 | 3.16 |
| shared [10, 20) | 37 | 1,019 | 419 | 600 | 989 | 30 | 0.1% | 2.43 | 1.030 | 2.95 | 2.86 |
| shared [20, 30) | 38 | 3,480 | 920 | 2,560 | 2,908 | 572 | 1.6% | 3.78 | 1.197 | 4.12 | 3.45 |
| shared [30, 40) | 133 | 19,454 | 4,280 | 15,174 | 15,137 | 4,317 | 12.0% | 4.55 | 1.285 | 4.85 | 3.77 |
| shared [40, 50) | 100 | 17,550 | 3,215 | 14,335 | 12,453 | 5,097 | 14.1% | 5.46 | 1.409 | 5.85 | 4.15 |
| shared [50, 70) | 21 | 5,669 | 683 | 4,986 | 4,027 | 1,642 | 4.6% | 8.30 | 1.408 | 8.91 | 6.33 |

**Readings**

- **No pool member beats v16 on any puzzle.** `detlns_dagger` ties on 339 puzzles, `detlns_vr128` on 157, and
  everything else on only the 17 tiny/trivial ones. So best-of-pools per class gives nothing more. The pools have
  been merged and polished out.
- **Independent, shared and mixed hold 92% of the 36k gap** (13.4k + 11.7k + 8.1k). Multiplicative is 7.9%. Tiny
  is already optimal.
- **The gap grows with target size, from 5% to 40%, in every class.** Puzzles with mean target size of 30 bits or
  more hold 32.7k of the 36.1k (91%), and puzzles of 100 or more public instructions hold 33.2k (92%).
  Below 20 bits we are within 5% of public.
- **Biggest cells:** independent with ≥ 40 bits (10.3k, 132 puzzles), shared with 30–50 bits (9.4k, 233 puzzles),
  and mixed with ≥ 40 bits (5.9k, 94 puzzles).
- **Per target**, v16 spends 5.98 instructions against 4.64 in public (+1.34). The difference per target is
  +2.0 in independent, +1.6 in mixed, +1.3 in shared and +0.46 in multiplicative.
- **Number of starts doesn't matter much.** v16/public is 1.28–1.32 for 1–6 starts. Single-start puzzles are no
  worse than the rest relative to public, although they cost more per target.

## 2. Failure modes

All counts below come from replaying the programs into value DAGs: one recipe per distinct value, in creation
order. "Public" columns are aggregate counts over the 124,833 reference file. No recipe from it was looked at
individually or reused.

### 2.1 What is *not* the problem

| Check | v16 | Public ref |
|---|---:|---:|
| Instructions that recompute a value already held (redundant) | **0** | 0 |
| Instructions that recompute a value that was evicted (register spill) | **0** | 0 |
| Dead instructions (non-target values with no use) | **0** | 0 |
| Programs that peak at ≥ 47 live values | 44% (independent 81%) | 27% (independent 64%) |

- **Without the register limit, v16 would be exactly as long.** Its unlimited-register length is its number of
  distinct values, which equals its instruction count (160,885).
- **The 48-register limit only costs anything indirectly**, by blocking some LNS moves. I measured that cost
  directly with value-set LNS on 16 puzzles: 4 per class, at the 20/45/70/95% length quantiles, 60 s each, from
  v16, same seed.

| 16-puzzle sample | Total |
|---|---:|
| v16 | 2,995 |
| v16 + 60 s LNS, 48 registers | 2,984 (−0.37%) |
| v16 + 60 s LNS, **128 registers** | 2,974 (−0.70%) |
| Public ref | 2,314 (v16 is +29.4%) |

- **The register limit is worth about 0.3%** of length under LNS.
- **More LNS on v16 also buys little.** The engine runs 0.2–3 M moves per minute, 99% of the accepted moves are
  plateau moves, and it still finds only about 0.4% per minute. v16 sits deep in a local optimum that is about 30%
  above the public lineage on the same puzzles.
- None of the pool members (`vr128`, `detlns_*`, `star_match`, `mitm_fast`, `bd_*`) beats v16 on any puzzle.

**So the gap is structural.** It comes from the shape of the value DAG our constructors build, not from registers,
redundancy or polishing time.

### 2.2 Where the extra instructions are

Instructions = new targets + helpers (non-target values). So the whole 36,052 gap is helpers: **4.98 helpers per
target against 3.64**.

| Decomposition of the 36,052 excess | v16 | Public | Excess |
|---|---:|---:|---:|
| Instructions up to and including the first target | 33,559 | 28,021 | **+5,538** (15%) |
| Instructions after the first target | 127,326 | 96,812 | **+30,514** (85%) |
| Helpers serving one target only (private) | 41,123 | 32,902 | +8,221 |
| Helpers on the path to ≥ 2 targets | 92,864 | 65,033 | +27,831 |
| Targets built with another target as an operand | 4,695 | 2,080 | +2,615 |
| Targets later used as an operand | 40% | 22% | |
| Squarings x·x | 1,036 | 2,488 | −1,452 |

**By operation shape (the clearest signature).** Each instruction is labelled by its operands relative to its
result v:

| Shape | Definition | v16 | Public | Excess |
|---|---|---:|---:|---:|
| `addsub_big` | ± of two operands both within 16 bits of v (linear combination of comparable values) | 79,967 | 56,245 | **+23,722** |
| `mul_small` | v = x·k with k ≤ 8 bits (radix shift / Horner step) | 24,073 | 10,132 | **+13,941** |
| `mul_mid` | product with the smaller factor between 8 bits and 30% of v | 5,757 | 4,295 | +1,462 |
| `mul_bal` | product with both factors ≥ 30% of v's bits (balanced split, X·Y ≈ v) | 22,866 | 25,590 | **−2,724** |
| `addsub_corr` (+ chained) | v = x ± r, r at least 16 bits smaller than v (final correction) | 25,117 | 25,416 | −299 |
| `div` | | 3,105 | 3,155 | −50 |

By class, `addsub_big` / `mul_small` / `mul_bal` excess is:

| Class | `addsub_big` | `mul_small` | `mul_bal` |
|---|---:|---:|---:|
| independent | +8.4k | +7.1k | −2.8k |
| shared | +8.1k | +3.0k | +0.5k |
| mixed | +5.3k | +3.4k | −0.7k |
| multiplicative | +1.9k | +0.4k | +0.3k |

Helper size relative to the largest target. In independent puzzles, **+11.5k of the 13.4k excess are helpers at
60–90% of the target size**: the partial sums of radix and Horner chains. Public has fewer helpers there, more
balanced products, and more near-target (≥ 90%) values. In shared and mixed the excess is spread over 10–80%.

How the 6,708 independent targets are finished (last instruction):

| Last step of the target | v16 | Public |
|---|---:|---:|
| small correction `BIG ± r` | 1,442 | **3,538** |
| `x·k`, k ≤ 8 bits | **1,427** | 82 |
| comparable ± | 3,697 | 2,752 |

**Reading.** Our constructors (backward demand `u·q ± r`, radix/Horner, learned forward planner + LNS) write a large
value as **small-multiplier steps plus additions of comparable-size partial values**. That shape is a mixed-radix
chain, about one instruction per 6–8 bits, with every partial value private to one or two targets. The public
programs build **shared half-size helpers**, combine them in **balanced products** X·Y that land close to a
target, and finish with one small correction. This happens about 2.5× as often, and the near-target product is
often reused for the next target (5.7 one-instruction targets per puzzle against 4.4). Our LNS can't move from one
shape to the other: the change touches dozens of values at once, which is far beyond a ≤ 3-new-value regrow.

### 2.3 The worst 10 puzzles by excess over public

| Puzzle | Class | Targets × bits | Starts | v16 | Public | Excess | Δ`addsub_big` | Δ`mul_small` | Δ`mul_bal` | First target: v16 / public |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| scored_0051 | independent | 32 × 59 | 2 | 378 | 260 | 118 | +137 | +40 | −33 | 102 / 58 |
| scored_0218 | independent | 32 × 59 | 1 | 374 | 263 | 111 | +134 | +61 | −37 | 149 / 64 |
| scored_0321 | independent | 32 × 59 | 4 | 369 | 259 | 110 | +32 | +61 | −9 | 71 / 36 |
| scored_0263 | mixed | 32 × 52 | 2 | 313 | 203 | 110 | +64 | +58 | −19 | 34 / 55 |
| scored_0729 | independent | 32 × 59 | 2 | 371 | 261 | 110 | +116 | +64 | −38 | 157 / 59 |
| scored_0982 | independent | 31 × 59 | 1 | 363 | 254 | 109 | +77 | +79 | −37 | 244 / 52 |
| scored_0369 | shared | 31 × 53 | 4 | 308 | 199 | 109 | +108 | +46 | −22 | 91 / 33 |
| scored_0269 | independent | 32 × 59 | 3 | 366 | 258 | 108 | +63 | +75 | −31 | 46 / 57 |
| scored_0255 | independent | 32 × 59 | 5 | 364 | 257 | 107 | +64 | +69 | −16 | 31 / 61 |
| scored_0094 | independent | 29 × 59 | 5 | 342 | 236 | 106 | +47 | +68 | −36 | 30 / 30 |

Over these 10, Δ`addsub_big` + Δ`mul_small` = +1,463 against an excess of 1,098, partly offset by −278 balanced
products. That is the same signature as the full set. What the programs do badly:

- **scored_0051** (and 0218, 0729, 0982): the first target appears only after 102–244 instructions. That prefix is
  a hub of radix values: 1, 2, 4, 8, 16, 32, then products of starts and dozens of `x·k ± y` partials at 20–48 bits.
  Afterwards each target costs 7–39 more instructions, in runs like `+32 +32 +32 +32 *37 −32 +32 *46 …`: additive
  walks at mid size followed by a small-multiplier step. Public uses squarings and 26–34-bit helpers (5–7 per
  puzzle against 0–1 in v16), then `*58`/`*60` balanced products and a final `±`. It gets 1–4 instructions per
  target for most of the second half.
- **scored_0553** (worst ratio, 1.68×, shared, 31 × 44 bits): v16 spends **101 instructions before the first
  target** (a 36-bit one). After that it pays 1–3 per target, as public does. Public reaches its first target (the
  58-bit maximum) in 31 instructions. 70 of the 84 excess are in the hub. The same pattern (hub much larger than
  needed, cheap tail) appears in 0369 (91 against 33).
- **The `mul_small` excess is radix and Horner shifts.** In independent puzzles v16 finishes 1,427 targets as
  `x·k` with k ≤ 8 bits (public: 82). That needs an exact private x = t/k, built by its own chain.
- **No redundant recomputation, no spill, no dead code in any of them.** All 10 peak at 47–48 live values, as do
  the public programs for the same puzzles.
