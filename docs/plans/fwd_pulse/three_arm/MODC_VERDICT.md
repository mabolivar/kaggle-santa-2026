# modC-only screen: verdict (owner comment 7867903563)

**Not recommended for confirmation.** modC does not beat the best fixed arm (modA, 458) in aggregate.

## Setup

- **Code:** commit 1e5e28f, frozen `git archive` export.
- **Command:** `scripts/lns_screen.py --arms modC --workers 4`.
- **Panel:** the 12 gate 2 practice IDs.
- **Input:** each ID's replayed 30 s C program from `three_arm/run/results.jsonl` (sha 54501e30…). The inputs total 534, matching the archived 30 s C checkpoint.
- **LNS:** `value_lns_sq` (sha 6b01e7fd…), seed 1, 270 CPU-s whole-worker cap.
- **Runtime:** 13:43–13:56 UTC.
- **Ledger:** 12/12 done; no stop, duplicate or input mismatch.
- **CPU:** 3,143.8 CPU-s; max worker 262.7 s; 0 budget breaches.
- **Outputs:** `three_arm/modc_run/`. The ctrl, C and modA outcomes are the archived 36 from `lns_run/results.jsonl`.

## Per-ID replayed writes

| ID | C input | ctrl | C | modA | modC |
|---|---|---|---|---|---|
| 0006 | 26 | 21 | 21 | 21 | 21 |
| 0024 | 29 | 25 | 25 | 25 | 25 |
| 0114 | 47 | 38 | 38 | 37 | 37 |
| 0116 | 64 | 57 | 58 | 58 | 57 |
| 0118 | 35 | 32 | 31 | 31 | 31 |
| 0136 | 48 | 39 | 40 | 38 | 39 |
| 0146 | 37 | 34 | 33 | 33 | 33 |
| 0159 | 27 | 24 | 25 | 24 | 25 |
| 0166 | 41 | 31 | 31 | 31 | 31 |
| 0170 | 28 | 23 | 23 | 23 | 23 |
| 0186 | 116 | 107 | 104 | 107 | 108 |
| 0198 | 36 | 30 | 31 | 30 | 30 |
| **Total** | 534 | 461 | 460 | 458 | 460 |

## Comparisons

| modC vs | Net | W/T/L | Largest regression | Net excluding largest win |
|---|---|---|---|---|
| ctrl (461) | −1 | 3/7/2 | 1 | 0 |
| C (460) | 0 | 4/7/1 | 4 (0186) | +1 |
| modA (458) | +2 | 1/8/3 | 1 | +3 |

- **Interaction:** (C − modC) − (ctrl − modA) = 0 − 3 = −3. The square/tsum LNS gains do not add on top of the C initializer.
- **Unique incremental savings:** Σ max(0, min(ctrl, C, modA) − modC) = **0**. The four-way per-ID minimum stays at 454.

**Rule:** recommend independent confirmation only if modC beats the best fixed arm in aggregate and still wins after excluding its largest gain. It does not (+2 vs modA), so it is not recommended.

## Smoke-test exposure and isolation (owner comment 7868176760)

Before launch, an 8 s dry run of `practice_0006`, a panel ID, went 26 → 21. Its output went to a scratchpad directory outside the repo and is excluded from every result.

**Isolation checks:**
- **Separate process:** the timed run was a new process started from the frozen 1e5e28f export. It reads only the archived `three_arm/run/results.jsonl` and the practice CSV. It does not read the dry-run directory or any earlier LNS output.
- **No carried state:** no witness, tuning or selection carried over. Seed 1 is fixed, and the parameters are `value_lns_sq` defaults, the same as in modA.
- **One timed job per ID:** 12 rows, 12 unique IDs, all with arm modC. No duplicates.
- **Inputs match the archives:** for all 12 IDs, the input program SHA and the `before` count equal the archived C rows in `lns_run/results.jsonl`. The runner also checks the input hash per row, and it reported no mismatch. The frozen IDs equal the 12-ID panel.

**Sensitivity excluding 0006 from all arms:**

| Arm | Total writes (11 IDs) |
|---|---|
| ctrl | 440 |
| C | 439 |
| modA | 437 |
| modC | 439 |
| Pooled minimum (ctrl, C, modA) | 433 |

- modC vs modA: +2. The other comparisons are also unchanged, because all four arms reached 21 on 0006.
- Unique incremental savings stay at 0.
- The conclusion is the same: not recommended.

## Closed

The owner closed the screen in comment 7868374193:
- The screen gate failed.
- No confirmation and no production change.
- The archived results are kept and workers stay stopped.
- No reruns, expansion or scored work.
