# CG-2 accounting clarification (owner 7876636501; existing logs only, no reruns)

## Stage B CPU: 1,177.45 is the right figure; ~1,019 was stale

- `cg2_run/stage_B.jsonl` holds 20 iterations, then a summary. The summary has cpu 1,177.45 and worker_cpu_s 1,177.52, with t_utc 22:49:33. The file mtime is 22:49:33.6. Iteration 17 is at 1,018.95; iteration 20 is at 1,177.44.
- The `pkill -f "cg2_run.py B"` ran at 22:49:43, ten seconds after the summary. It found no running process.
- **So B was not cut short.** It reached its natural end under its 1,200 CPU-s cap: 20 iterations, best 113, model bounds 56–62. The 22:49 progress line said "stopped at the user's instruction … about 1,019 CPU-s". That figure came from the iteration-17 line I had read earlier, not from the final log. The B figure of record is 1,177.45 CPU-s, with B ending at the gate (113, miss).

## Dual-priced CG: development smokes versus the run

| item | cap (CPU-s) | measured CPU-s | result |
|---|---|---|---|
| smoke 1 (first pricing, columns re-proposed) | 120 | 120.18 | 113 |
| smoke 2 (pool-exclusion fix) | 150 | 168.82 (cap overran) | 113 |
| smoke 3 (hub-cost / cut / reserve fixes) | 200 | 151.15 | 113 |
| **smokes total** | | **440.15** | |
| run (`stage_CG.jsonl`) | 1,100 | 1,090.38 | 113 |

- The progress note's "~290 CPU-s" covered only smokes 1 and 2 (120.18 + 168.82 = 289.0).
- The "150 CPU-s smoke" quoted there is smoke 3. It was **not** included in the ~290.
- Corrected total: 440.15 CPU-s of development smokes, plus 1,090.38 CPU-s for the run.
- Each smoke ran on 1 core. The smokes kept no log files; the figures above come from their console output in the session transcript.

## Protocol record

- **Who directed the replacement:** the user (the principal) directed it in chat, not the owner. The posted protocol (7875831193) stops on a B miss. B had already missed, so the dual-priced CG smokes and run come after the matched experiment. They are recorded separately from it and are not a protocol arm.
- **Other changes besides dual pricing:** the candidate filters (anti-circular rule, pool exclusion) and the solver setup also changed. No effect can be attributed to dual pricing alone.
- **Status:** CG-2 is closed at the B gate. C was not run. All workers are stopped. Hashes and logs are preserved in `cg2_run/`.
