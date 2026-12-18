# Gate 1 rerun of the 10 certificates lost to the out-of-memory kill

The first gate 1 pass (`../gate1/`) lost 10 certificates when one worker was killed for running out of memory and the process pool broke. These 10 were rerun one at a time, each with a 300 s CPU cap, under `ulimit -v 12000000` (about 11.4 GiB). The engine was the gate 1 engine (commit 3eb060e), before the U8 fix.

| Certificate | Result | U | L | Certified |
|---|---|---|---|---|
| practice_0103 | proved | 5 | 5 | 5 |
| practice_0118@33 | proved | 6 | 6 | 6 |
| practice_0010@124 | CPU cap, bounds valid | 14 | 5 | 5 |
| practice_0200@122 | CPU cap, bounds valid | 13 | 5 | 5 |
| practice_0076@297 | CPU cap, bounds valid | 21 | 3 | 5 |
| practice_0090@145 | MemoryError at the 11.4 GiB limit | – | – | 5 |
| practice_0187@188 | MemoryError | – | – | – |
| practice_0032@121 | MemoryError | – | – | – |
| practice_0030@127 | not run | – | – | – |
| practice_0002@230 | not run | – | – | – |

- **Not run.** practice_0030@127 and practice_0002@230 never searched. The U8 harness change landed in the working tree while this rerun was in progress. Its per-worker memory limit (80% of RAM) was above the outer `ulimit -v`, so `setrlimit` failed and each row was recorded as `worker exit 3` after 0.001 s. The harness now clamps its limit to any outer limit, and a test covers this.
- **Verdict on correctness.** Every completed row is correct: no wrong optimum, every L ≤ certified ≤ U, every program replays.
- **Verdict on robustness.** Gate 1 fails on robustness: 3 certificates ran out of memory and 2 did not run. U8 addresses both. Re-running the 5 unfinished certificates with the U8 engine needs approval.

**Superseded (2026-12-18).** The 5 unfinished certificates were re-run on the U8 engine (`../gate1_u8/`): all 5 finished with valid bounds and no memory failure. The final gate 1 verdict (66 of 66 valid, 58 proved) is in `../gate1_analysis.md`.
