# Full scored pass: closeout (2026-12-19)

**Result.** The staged candidate scores **150,854**, independently replayed from the serialized file. That is 1,087 fewer writes than the verified 151,941 baseline (−0.72%) and 14,108 above the 136,746 target. The candidate is staged only: the Kaggle upload is held for explicit release.

## Artifact
| Item | Value |
|---|---|
| Path | `/home/user/wt3/fullpass/out/submission.csv`, in the implementation workspace (the cloud container), not committed to this public repository |
| SHA-256 | 944c3c9bd3d27966bb8c66c3b600f07b068fe16baf01af151248591bd9b4e59c |
| Format checks | header `id,program`; 1,000 rows; unique IDs in exact template order; compact JSON cells like the template |
| Scoring | `score_submission` on the reloaded file inside `assemble`, then a second, separate process that replayed every row from the CSV: both gave 150,854 |
| Against baseline | 401 IDs shorter, 0 longer, 599 identical |
| Baseline | v19b at 51efb41 (`artifacts/v19b_merge_candidate.csv.xz`) unchanged and preserved |

## Coverage
- **Ledger:** 1,000 rows and 1,000 unique IDs, so there are no duplicates.
- **The 20 IDs from before the container restart** (about 04:00 UTC) appear exactly once. The relaunch at 04:52 skipped them via the ledger.
- **Statuses:** 401 improved and 599 unchanged, all fully searched under the frozen configuration. 0 timed out, 0 errors, 0 unattempted. No fallback rows.
- **CPU:** 31.5 CPU-h in total; per-ID CPU at most 113.9 s against the 120 s cap; wall at most 114.8 s against 180 s; 0 budget breaches.
- **Lost time:** the restart cost about 52 min of four-worker time.
- **Workers:** the last ID finished at 12:38 UTC, before the 14:00 dispatch deadline. All workers and the progress updater stopped.

**Configuration** (`frozen.json`, export 447a4c7): initializer A (matched beam) for 30 s, then the unchanged `value_lns` (seed 1) from {constructed program, incumbent} with two lineages. This is the established beam + value LNS, because neither practice treatment qualified.

**Not done:** no tuning, scored retries, leaderboard feedback, upload, default change or DAgger change. Confirmation batches for the modified repair remain deferred.

The ledger, with the improved programs, stays in the workspace next to the CSV, not in this public repository. Committed here: `validate.json`, `assemble_summary.json`.
