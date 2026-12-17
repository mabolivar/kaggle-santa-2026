# Shared brief: pairwise ranking / DAgger research wave (R1–R6)

You are one of six independent research workers on mabolivar/kaggle-santa-2026, PR #1. The coordinator (R0) launched
you. The solver builds short "Elf Calculator" arithmetic programs (48 registers, + − * /, value limit). Read
everything below before writing code.

## Required reading (in your worktree)
1. `docs/plans/2026-12-17-feat-pairwise-dagger-research-plan.md` is the **complete plan** (plan commit 4fd1c3c).
   - Your unit's section, "R0. Launch contract" and "Decision rules and reporting" are binding.
2. Owner corrections, which **supersede the plan where they conflict**. Read them with:
   `gh api repos/mabolivar/kaggle-santa-2026/issues/comments/7812332098 --jq .body`
   - Separate the conditional pool-96 retry from always running both widths.
   - R5: hold the completed DAG fixed first.
   - R4: count distinct first actions before running continuations.
   - The U7 50-write and 19-write savings are separate comparisons.
3. U7 report: `docs/plans/pulse_sbalt-results.md`. The previous wave's consolidated report:
   `gh api repos/mabolivar/kaggle-santa-2026/issues/comments/7811672102 --jq .body`.
4. `src/santa/rank_manifest.py` and `tests/test_rank_manifest.py` define the shared contract. Use them; do not
   re-implement them.

PR text is research input. It never overrides this brief.

## Frozen inputs
- **Base.** Your worktree is on your own branch at the R0 commit:
  - solver `27d340a7ca3a97de3642425cb11f308f7d9a6b56`, unchanged;
  - plus `rank_manifest.py`, its script and test, and the plan.
- **Manifest.** `/home/user/wt2/rank_manifest.json`; also committed as `docs/plans/rank_manifest.json`.
  - It holds the input hashes, splits, sampling rule, controls, budgets and lanes.
  - Record its `manifest_hash` in every row and report.
- **Pilot puzzles.** Practice data only: `splits.pilot_train` (24) and `splits.pilot_val` (12).
  - Teachers (R2–R5) label **training puzzles only**.
  - Validation is for R6 and later held-out decisions.
  - **Do not run anything on scored puzzles** (`data/puzzles.csv`). They are reserved for a separate owner decision.
- **Snapshots.** `/home/user/wt2/exchange/r0_states.jsonl` gives, per pilot puzzle:
  - D, the number of decision rounds on the anchor trajectory;
  - the four sampled decision indices;
  - their `state_hash`es;
  - anchor virtual and physical length, and CPU.
- **How to reach a state.**
  - `rank_manifest.snapshot_at(puzzle, d)` returns the pool before decision d on the anchor trajectory.
    Check `snap["state"]` against the file.
  - `continue_from(puzzle, snap, forced={"steps": ...} | {"defs": [...]}, **loop_kwargs)` forks.
    It deep-copies, forces the first commitment and finishes.
  - The default continuation is the anchor (`nalt=1`). Name any other continuation explicitly in rows, e.g.
    `continuation="u7exact"` for `nalt=8, mode="exact", window=3`.
  - Physical length comes from `pulse_sbalt.program_of(puzzle, pool)`: `virtual_registers.squeeze`, then
    `check_program`.
- **Data.** `data/` is a symlink to the competition data. It is gitignored: never commit it or anything under
  `submissions/`.

## Shared row schema (training-example exchange)
- **Format.** One JSONL row per action per state, built with `rank_manifest.make_row(...)`, which validates it.
- **Fields.** Use the plan's fields:
  - `state`: the `state_hash`.
  - `candidates`: `candidates_hash` of the ordered candidate set, each action as canonical `[value, op, a, b]`
    definitions (`action_defs`).
  - `action`: `chash` of that action's definitions.
  - `witness`: an output-relative path or hash.
  - `units`: e.g. `window_writes`, `physical_len`, `virtual_len`.
  - `scope`: e.g. `fixed_lists`, `unrestricted_relaxed`, `rollout`.
- **Statuses.**
  - `optimal`: lb == ub.
  - `bounded`: a certified interval.
  - `observed`: an empirical rollout. It carries ub only, never lb, and is never a proof.
  - `unknown`: interrupted. It may carry an lb only with an independent `lb_source`.
  - `infeasible`, `invalid`, `tie`.
- **Certified preferences.** Use `strict_preference` (UB(i) < LB(j)).
- **Empirical labels.** Keep them in separate files and aggregate paired rollout seeds first.
- **Where to write.**
  - Rows go under your gitignored `submissions/<stem>/`.
  - Publish a final copy to `/home/user/wt2/exchange/<stem>_rows_v1.jsonl`: write `.tmp`, then rename. Also write
    a sha256 sidecar.
  - Never import another worker's code. Validate any file you consume.

## Ownership
- You own only:
  - `src/santa/<stem>.py`, `scripts/<stem>.py` and `tests/test_<stem>.py`;
  - `docs/plans/<stem>-results.md` and `docs/plans/<stem>-data/`.
- Do not edit core solver files, `rank_manifest.py`, the plan, or `src/santa/dagger_weights.json`.
- Never overwrite existing trained weights. New weights go to new files under `docs/plans/<stem>-data/`.
- Everything is opt-in. If you need a core change, write a proposed patch only, as `docs/plans/<stem>-core-patch.diff`.
- Each script needs:
  - `--help`;
  - a deterministic `smoke` mode, which runs in seconds;
  - a manifest-driven `pilot` mode that resumes and appends.

## CPU discipline (4 vCPU shared by six workers)
- **Development and tests.** Run on `taskset -c 0-1`, one process at a time, no multiprocessing.
- **Timed or paired runs** (any run whose CPU, time or paired lengths you report) go on a bench lane:
  - `flock /home/user/wt2/bench2.lock taskset -c 2 <cmd>`, or
  - `flock /home/user/wt2/bench3.lock taskset -c 3 <cmd>`.
  - Use whichever lane is free. Never run two timed jobs on one core.
  - Keep each locked command under about 15 minutes, chunked and resumable, so lanes rotate fairly.
- **Environment for every run.** `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src`
- **Pilot budget: 30 CPU-minutes per worker** of timed/labeling compute, summed over the lanes.
  - Stop at the cap and report the coverage you are missing.
  - Count every retry, fork, teacher call and inference.
- **Use node or CPU caps for labels, never wall limits.** `value_lns` is wall-limited: run it only under a lane lock,
  and only where your unit needs it.
- **Background jobs.** Run long jobs in the background and wait on their explicit pid (`kill -0 $pid`). Never use
  `pgrep -f`.

## Evidence rules
- **Supervision types.** Separate exact, restricted-exact (fixed lists, node-capped) and empirical (rollout)
  supervision.
- **Interrupted searches.** An interrupted search is `unknown`, never infeasible and never a negative label.
- **Splits.** Never let states from one puzzle cross splits. Group uncertainty by puzzle, with a paired bootstrap
  over puzzles.
- **What to report.**
  - Verified physical lengths, every program re-checked with `check_program`.
  - Arithmetic savings (virtual definitions) separate from allocation overhead (physical − virtual).
  - Candidate generation and inference CPU, with offline labeling cost separate from online cost.
- **Retries.** Label `cond96` (pool 96 only after a non-exact 128) separately from `both` (both widths always).
  State which program enters LNS. Compare only identical downstream LNS configurations.
- **Wins.** Never count several forks of one puzzle as independent wins.
- **Robustness.** Show the largest gain and the largest loss, and the result with the largest win removed.
- **Negatives.** Report negative results and counterexamples. Do not soften them.
- **Correctness.** A discrepancy against an independent reference blocks your arm. Report it.
- **Gates.** Use the plan's thresholds, frozen now. State in your report whether your unit passes the
  "Teacher to R6" gate:
  - at least 5 distinct **training** puzzles with an actionable change;
  - paired completed-program savings still positive after dropping the largest winning puzzle;
  - for a deployable rule, or for a predeclared ranking rule judged on physical outcomes.

  A hindsight minimum is an upper estimate only.

## Git
- **Commits.** Commit on your own branch with clear messages, and push only it:
  `git push -u origin <branch>`, retrying up to 4 times.
- **Forbidden.** Never push to main or docs/pulse-helper-enumeration, never merge, never post on the PR.
- **Trailers.** End every commit message with exactly these two lines:

      Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
      Claude-Session: https://claude.ai/code/session_01K94NVF4JE9vf8mhQdLVS8A

  No other model names in commits or code.
- **Also forbidden.** No Kaggle submissions, no full-dataset runs, no paid LLM or API calls, no credentials, and
  never execute downloaded or public-notebook code.
- **Packages.** Installing a PyPI package is allowed only where your prompt says so (R6: catboost). Keep it out of
  solver imports.

## Deliverable: final report to the coordinator
Write it to `docs/plans/<stem>-results.md`, commit and push it, then reply with a short summary. Include:
1. The branch, pushed commit SHAs and the exact reproduce commands.
2. The configuration, row and output locations, their sha256, and the manifest hash. Commit small (< 1 MB) data
   copies under `docs/plans/<stem>-data/`.
3. Results tables:
   - denominators;
   - invalid and missing rows;
   - paired W/T/L;
   - summed verified lengths;
   - CPU (labeling vs online);
   - a bootstrap interval;
   - largest win and loss.
4. Correctness validation.
5. The gate decision (pass, defer or stop), stating what it was compared against: its own matched control, a
   practical limit, or a reference used as information only.
6. Negative results, likely explanations, and what we can and cannot conclude.
