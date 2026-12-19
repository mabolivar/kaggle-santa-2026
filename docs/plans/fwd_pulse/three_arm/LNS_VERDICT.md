# Practice LNS screen: verdict (2026-12-19)

**Run.**
- 36 of 36 jobs on 4 workers, frozen export 621839f.
- Results: `lns_run/results.jsonl`; analysis: `lns_analyze.py`, output in `lns_run/analysis.txt`.
- **Budget:** whole-worker CPU at most 263.6 s against 270, 0 breaches; 9,450.8 CPU-s in total.
- **Integrity:** every output replayed and none was longer than its input.

| Arm (270 CPU-s of LNS, seed 1) | Before | After |
|---|---|---|
| ctrl: A + `value_lns` | 545 | 461 |
| C + `value_lns` | 534 | 460 |
| modA: A + `value_lns_sq` | 545 | **458** |

| Against ctrl | W/T/L | Net saving | Excluding largest win | Qualifies |
|---|---|---|---|---|
| C + LNS | 3/5/4 | 1 | −2 | no (4 regressions) |
| modA | 4/7/1 | 3 | 2 | no (1 regression: 0116, 58 against 57) |

**Reading.**
- **C:** its 11-write construction lead (534 against 545) almost entirely disappears after repair, leaving 1 write. The owner asked how much survives LNS: about 1 write in 11, inside the noise of a single seed.
- **modA:**
  - The modified repair fires often: square repairs on every parent, target-sum repairs on 10 of 12.
  - It saves 3 writes net, 2 after dropping its largest win, but it has one regression, so it does not qualify.
  - It does meet the confirmation-batch criterion (net saving after dropping its largest win).
  - The confirmation batches are **deferred**: the full scored pass (7859624954) has priority on all four cores.
- **C** does not meet the confirmation criterion (−2).

**Consequence for the full pass** (rule fixed in `../full_pass/PLAN.md` before these results): neither treatment qualifies, so the pass uses the established beam + value LNS (initializer A, `value_lns`).
