# Santa 2026 – Elf Calculator: Working Report

> Living document. One section per iteration; newest results at the top of §4.

## 1. Problem summary

- 1,000 scored puzzles (`data/puzzles.csv`), 200 practice puzzles with labels (`data/practice_puzzles.csv`).
- Each puzzle: 48 registers, 1–8 starting values in registers `0..k-1`, ~27 targets on average (up to 32), and a `value_limit` ≤ 10^18.
- A program is a list of `["op", i, j, d]` with `op ∈ {+, -, *, /}`. Results must be positive integers ≤ `value_limit`, and division must be exact.
- Every target must appear in some register at least once.
- **Score = total number of instructions over 1,000 puzzles (lower is better).** There's no partial credit: any invalid program rejects the whole submission.
- Practice families: `independent`, `shared`, `multiplicative`, `mixed`, `tiny`.

| Reference point | Score |
|---|---:|
| Trivial lower bound (1 instruction per new target) | 26,902 |
| Public leaderboard top (mid-Dec 2026) | ~124k |
| `sample_submission.csv` baseline | 1,490,379 |

## 2. Repository layout

```
data/                 competition CSVs (not committed, see README)
src/santa/io.py       puzzle loading, submission read/write
src/santa/verify.py   exact replay of the calculator rules (run before every submit)
src/santa/solver.py   machine (register file + LRU allocation) and policies
scripts/solve.py      solve → verify → write submission; per-family stats on practice
submissions/          generated CSVs (not committed)
report/REPORT.md      this file
```

## 3. Method

### 3.1 Verification
`verify.check_program` replays each program with the official rules, including the instruction count, cell size,
register range, defined sources, positivity, exact division and the value limit. It scores
`sample_submission.csv` at exactly 1,490,379, matching the expected value.

### 3.2 Policy v1 – greedy + recursive mixed-radix builder
- **State:** the set S of values currently held in registers.
- **Target order:** first emit any target that's reachable in one step (repeating until none is left), then build the smallest remaining target.
- **Construction of a target t** (cheapest found):
  - 0 steps: t is already in S.
  - 1 step: `a op b`.
  - 2 steps: `x op c`, where x is a one-step value.
  - Otherwise, a bounded beam search over `t = a·q + r`, `t = a·(q+1) − s`, `t = a ± d`, halving, and +1. Here `a ∈ S` acts as the radix, and the search recurses on q, r, s and d.
- **Registers:** LRU eviction, with the leaves of the expression being emitted pinned.

### 3.3 Policies to add next
- [ ] Policy portfolio: run several policies per puzzle and keep the shortest valid program.
- [ ] (next) …

## 4. Results log

| Iter | Date | Policy | Practice score (LB ratio) | Scored total | Kaggle LB | Notes |
|---|---|---|---:|---:|---:|---|
| 0 | 2026-12-15 | sample_submission | – | 1,490,379 | – | provided baseline |
| 1 | 2026-12-15 | v1 greedy + mixed-radix | TBD | TBD | TBD | first submission |

## 5. Observations / error analysis
- Per-family ratios (score / lower bound) on the practice set: see §4 notes.

## 6. Next steps
1. Address the advisor's review findings.
2. Add a new policy and keep the best program per puzzle.
