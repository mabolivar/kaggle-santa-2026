# A2 and A1 run record

- **Design:** owner comment 7857388132 on PR #1 (`../owner_comments/7857388132.md`).
- **Approval:** the user in chat on 2026-12-19, to build and run here ("Yes"), with a budget of "5 mins per puzzle in each experiment".
- **Budget:** 300 CPU-s per puzzle per experiment, split equally across that experiment's arms.
  - A2: 4 arms × 75 s.
  - A1: 2 arms × 150 s.
  - Ceiling: 12 parents × 2 experiments × 300 s = 2.0 CPU-h.
- **Parents:** the 12 gate 2 practice parents, as exploratory cases.
- **Checkpoints:** 1 s, 30 s and the cap. No 300 s arm.
- **Code:** frozen export of e305c51. Command: `scripts/a1a2_run.py --workers 3`.
- **Implementation notes:**
  - A2 arms live in `src/santa/a2_search.py`. A2 `dfs_recipe` keeps the generator's own child order (`_children`, by generator score).
  - A1 arms live in `src/santa/fwd_dfs.py`. A1 "reuse" counts the (t, a, form) decompositions that use the helper.
  - Peak memory is the worker's `ru_maxrss`, which includes pages inherited from the parent process.

- **Container restart (2026-12-19):** the first run stopped after 17 of 72 jobs. Those rows are kept in `results.jsonl`. The other 55 were resumed with `--skip` from a frozen export of 8c1cff2 (algorithm code identical to e305c51; only the runner gained `--skip`), writing to `part2/`.
