# CG-1 matched practice screen: verdict

**Adaptive pricing does not advance. No comparison gate passes.**
- No CG-1 block beat its original window in either arm.
- Unchanged value LNS saved 1 write (practice_0030, 113 → 112).
- Exploratory practice only. There is no portfolio gain and no optimality claim.

## Run

- **Code:** frozen at 5bf3dad (`SCREEN_FREEZE.md`), run from a `git archive` export at 20:56–21:04 UTC.
- **Cells:** 33/33 completed. No stop, incomplete worker or budget breach.
- **Integrity:** every input hash matched its control (11 hashed individually; archive blob 2cd5d167… checked before launch). Every output replayed with `check_program`; none was longer than its input.
- **CPU:** 1,464.0 CPU-s of the 3,960 allowed.

| Arm | Total CPU-s | Max per cell |
|---|---|---|
| lns | 1,245.2 | 113.5 |
| fixed | 95.2 | 16.7 |
| adaptive | 123.6 | 17.0 |

The CG arms finished every window well inside the cap; none fell back on timeout.

- **Shutdown:** all workers exited by 21:04 UTC.
- **Raw data:** `screen_run/` (results.jsonl with output programs and hashes, config.json, summary.json, analysis.txt).

## Paired physical writes

| ID | Control | lns | fixed | adaptive |
|---|---|---|---|---|
| 0027 | 171 | 171 | 171 | 171 |
| 0026 | 125 | 125 | 125 | 125 |
| 0010 | 117 | 117 | 117 | 117 |
| 0022 | 116 | 116 | 116 | 116 |
| 0032 | 115 | 115 | 115 | 115 |
| 0014 | 113 | 113 | 113 | 113 |
| 0030 | 113 | **112** | 113 | 113 |
| 0004 | 106 | 106 | 106 | 106 |
| 0011 | 97 | 97 | 97 | 97 |
| 0020 | 89 | 89 | 89 | 89 |
| 0007 | 79 | 79 | 79 | 79 |
| **Total** | 1,241 | **1,240** | 1,241 | 1,241 |

| Comparison | Writes saved by the first arm | W/T/L | Excluding its strongest win | Largest regression |
|---|---|---|---|---|
| adaptive vs lns | −1 (−0.08%) | 0/10/1 | −1 | 1 |
| adaptive vs fixed | 0 | 0/11/0 | 0 | 0 |
| fixed vs lns | −1 | 0/10/1 | −1 | 1 |

**Gates for adaptive:**
- save ≥ 3% vs lns: fails (−0.08%);
- win ≥ 3 IDs vs lns: fails (0);
- beat fixed: fails (tie);
- stay positive after removing its strongest win: fails, against both lns and fixed.

Fixed does not win robustly either, so the rule says stop.

## Masks and failures

| | fixed | adaptive |
|---|---|---|
| Windows (tiled, disjoint; reach 99.3% of 1,241 parent writes) | 97 | 97 |
| Windows attempted / improved | 97 / 0 | 97 / 0 |
| Oracle calls (masks evaluated) | 2,868 | 3,871 |
| Oracle feasible / infeasible within ≤ 2 helpers / unknown at 0.05 s | 796 / 873 / 1,199 | 858 / 1,978 / 1,035 |
| Feasible masks archived (incumbent cones + oracle blocks) | 25,096 | 25,113 |
| Hub proposals evaluated | 116 | 116 |
| LP solves | 0 | 2,818 |
| Windows priced out (no mask can have negative reduced cost) | 36 | 1 |
| Allocation or isolation failures (scheduling losses) | 0 | 0 |
| Duplicated helpers in accepted blocks | none (no block accepted) | none |

## Reading, and what could make this negative result misleading

- **Starting point.** The parents are value-LNS outputs after 270 CPU-s. Within windows of 4–20 writes, with exact live-out slots and ≤ 2 paid helpers, the cover DP never found a cheaper set of blocks than the window itself. Continued LNS found 1 write in 120 CPU-s.
- **Oracle reach.** About 40% of fixed-arm oracle calls and 27% of adaptive-arm calls ended unknown at the 0.05 s limit. Blocks needing more than 2 helpers are out of scope. A longer call limit or more helpers is untested here; testing it would need a new authorization.
- **Conservative block isolation.** A register read in the window counts as protected even when it is dead after the window, and the old values of slot registers are not inputs. This can hide savings that clobber dead inputs.
- **Small panel.** The panel is 11 controls of 79–171 writes. The longest parents (the U17 reservation) are untested.

## Process note (owner comment 7874453568)

The five-minute progress edits were missed between 20:36 and 20:56 UTC, during implementation and fixtures. Edits resumed at 20:56 (launch), 21:00 and 21:04 (finish).

## Closed (owner comment 7874705942)

- Neither variant advances. The run is closed and its records and exclusions are preserved.
- No retry, expansion, confirmation or scored work.
- A future design must first show that its generator can recover a shorter, physically legal replacement on a known improvable window.
