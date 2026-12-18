
### Seed 0 (PRIMARY)

| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | practice_0038 | 36 | 36 | R0 | 0.2 | 36 | 36 | 31 | 31 | +0 | +0 | +0 | 5 | 5 | +0 | yes |

### Seed 1 (secondary, not governing)

| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | practice_0038 | 36 | 36 | control | 0.2 | 36 | 36 | 36 | 32 | -4 | +0 | -4 | 0 | 4 | -4 | NO |

### Seed 2 (secondary, not governing)

| # | ID | v19b | best pre-existing | first | T (s) | R0 pre | ctl pre | R0 post | ctl post | raw post | inc pre | inc post | uniq R0 | uniq ctl | uniq inc | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | practice_0038 | 36 | 36 | R0 | 0.2 | 36 | 36 | 33 | 33 | +0 | +0 | +0 | 3 | 3 | +0 | yes |

### Seed-0 aggregates

| quantity | sum | without largest | without top two |
|---|---|---|---|
| incremental vs v19b, post-LNS (GOVERNING) | +0 | +0 (dropped []) | +0 (dropped []) |
| incremental vs v19b, pre-LNS | +0 | +0 (dropped []) | +0 (dropped []) |
| raw control - R0, post-LNS | +0 | +0 (dropped []) | +0 (dropped []) |
| raw control - R0, pre-LNS | +0 | +0 (dropped []) | +0 (dropped []) |
| unique incremental over best pre-existing, post-LNS | +0 | +0 (dropped []) | +0 (dropped []) |
| R0 unique savings over best pre-existing, post-LNS | +5 | +0 (dropped [5]) | +0 (dropped [5]) |
| control unique savings over best pre-existing, post-LNS | +5 | +0 (dropped [5]) | +0 (dropped [5]) |

Seed-0 incremental W/T/L post-LNS: 0/1/0 (wins [], losses [])

### Failures (arm retained v19b; block advancement if seed 0)

- seed 1 practice_0038 R0: test: practice incumbent (w5_manifest) standing in for v19b; None

Missing seed-0 pairs: none

### Frozen decision rule

- all 1 seed-0 pairs present and valid: **True** (1 valid, 0 missing)
- seed-0 incremental post-LNS without the largest winner > 0: **False** (+0)

**Verdict: DO NOT ADVANCE as a scoring component**

### Winners persisted: 5 programs shorter than v19b, 5 shorter than the best pre-existing row, replay ok 5/5 -> docs/plans/night/B_test/winners.jsonl

Exposed-subset arithmetic only (not a method effect, not a portfolio verification):
- v19b sum over these IDs: 36; best pre-existing: 36; best verified incl. this lane (any arm/seed): 31
| ID | best pre-existing | best now | source |
|---|---|---|---|
| practice_0038 | 36 | 31 | R0 s0 post |
