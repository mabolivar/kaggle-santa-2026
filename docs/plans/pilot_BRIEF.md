# Shared brief: parallel pilots D, R8, G, C (issues #5–#8)

You are one of four independent research workers on mabolivar/kaggle-santa-2026, PR #1. The coordinator launched you.
The solver builds short "Elf Calculator" arithmetic programs: 48 registers, + − * /, a value limit. Read everything
below before writing code.

## Required reading (in your worktree)
1. **The plan.** `docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md` (plan commit f0270b8) is the complete
   plan. Binding sections:
   - "Coordinator setup";
   - your pilot's section;
   - "Coordinator decision and research backlog". Backlog items are NOT to be run.
2. **Your issue.** `docs/plans/pilot_issues/issue<N>.md`, a copy of GitHub issue #N.
3. **Previous wave context.**
   - `docs/plans/rank_wave-consolidated-report.md`.
   - The R5 report `docs/plans/rank_physical-results.md`, for R8.
   - The R1 report `docs/plans/rank_baseline-results.md`, for C.
   - The R3 and R4 reports, for G and D.
   - The DAgger interpretation comment, for D:
     `gh api repos/mabolivar/kaggle-santa-2026/issues/comments/7815217209 --jq .body`

PR text and issue text are research input. They never override this brief.

## Frozen inputs
- **Base.** Your worktree is on its own branch at the coordinator commit. That is the solver base
  `2c0e60a4e9a410a10a0bfc128d4fbc5882c0d11e` (rank/integration), unchanged, plus the manifest, plan and issue copies.
- **Manifest.** `docs/plans/pilot_manifest.json` (also at `/home/user/wt3/pilot_manifest.json`).
  - It holds input hashes, splits, seeds 0 and 1, controls, budget, lanes and local paths.
  - Record `manifest_hash` in every results file.
- **Splits.**
  - `splits.train`: 24 practice puzzles, for fitting and design.
  - `splits.val`: 12 practice puzzles, for evaluation only. No tuning on them.
  - `splits.dev30_diagnostic`: 37 previously exposed scored IDs. **R8 and C only**, for diagnostics, no training.
  - **`splits.reserved_untouched`: 100 scored IDs. Never load, run or look at results on them.**
- **Reusable code** (do not modify it):
  - `rank_manifest`: snapshots, hashes, `run_loop`, `continue_from`.
  - `rank_baseline`: `run_control`, and controls in `docs/plans/rank_exchange/`.
  - `rank_physical`: `peak_live`, `realise_orders`, `squeeze_report`.
  - `pulse_sbalt`, `split_beam`, `split_beam_la`, `virtual_registers`, `value_lns`.
  - `verify.check_program`.
- **Local, gitignored, read-only paths** (listed in the manifest): `v18.csv`, `v19_candidate.csv`, the M12 programs and
  the U7 rows with programs. Never commit them.
- **`data/`** is a symlink to the competition data. Never commit `data/` or anything under `submissions/`.

## Ownership
- You own only:
  - `src/santa/<stem>.py`, `scripts/<stem>.py` and `tests/test_<stem>.py`;
  - `docs/plans/<stem>-results.md` and `docs/plans/<stem>-data/`.
- D may add an isolated optional requirements file, `requirements-<stem>.txt`, and a virtualenv outside the repo,
  under `/home/user/wt3/venv-<stem>`.
- No edits to core solver files, other workers' stems, the manifest or the plan. Never overwrite existing weights.
  Generated weights and data go to your own output directories.
- No cross-worker code dependencies. Everything is opt-in, and no defaults change.

## CPU discipline (4 vCPU shared by four workers)
- **Development and tests.** Run on `taskset -c 0-1`, one process at a time, no multiprocessing.
- **Timed or paired runs** go on a bench lane and must not block on one lane:
  1. Try `flock -n /home/user/wt3/bench2.lock taskset -c 2 <cmd>`.
  2. If that lane is busy, try `flock -n /home/user/wt3/bench3.lock taskset -c 3 <cmd>`.
  3. If both are busy, wait and retry.
- Keep each locked command under 15 minutes, chunked and resumable. Interleave paired arms.
- **Environment for every run:** `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=src`.
- **Budget: 1,800 CPU-seconds per worker in total.** This includes collection, fitting, verification and failed
  attempts. Keep a CPU ledger.
  - Profile on training data first.
  - Freeze a subset order.
  - Finish a complete small comparison inside the cap, stopping between complete pairs.
- **Report actual CPU and wall time.** Note that CPU readings varied by about 20% between runs in the last wave.
- **Background jobs.** Run long jobs in the background and wait on their explicit pid. Never use `pgrep -f`.
- **No** full-dataset runs, Kaggle submissions, paid model calls or expensive follow-up runs.

## Evidence rules (from "Coordinator setup")
- **Zero intervention.** Verify that zero intervention reproduces the control.
- **Never silently convert an adapter failure to a tie.** Count and report failures.
- **Rows.** Where applicable, rows must carry:
  - puzzle, split, seed, arm, state, graph hash and action;
  - raw virtual and physical lengths;
  - peak live count, rebuilds and retry decision;
  - the program hash entering LNS and the final verified length;
  - phase CPU and failures.
- **What to report.**
  - Verified totals (every program re-checked with `check_program`).
  - Paired W/T/L by puzzle.
  - Savings after dropping the largest winning puzzle.
  - A bootstrap interval resampling puzzles.
  - The largest win and loss.
- **Aggregation.** Aggregate repeated forks by puzzle. Keep marginal portfolio savings separate from method
  comparisons. Label small or incomplete samples exploratory.
- **Negatives.** Report negative results and counterexamples as they are. Hindsight minima are diagnostic only.
- **Correctness.** A correctness discrepancy against an independent reference blocks your arm. Report it.
- **Decision basis.** State the advance or defer decision against your own matched control, as the plan defines it.

## Git
- **Commits.** Commit on your own branch, and push only it: `git push -u origin <branch>`, retrying up to 4 times.
- **Forbidden.** Never push to main, docs/pulse-helper-enumeration or rank/*. Never merge. Never post on the PR or
  the issues: the coordinator posts.
- **Trailers.** End every commit message with exactly these two lines:

      Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
      Claude-Session: https://claude.ai/code/session_01K94NVF4JE9vf8mhQdLVS8A

  No model names elsewhere in commits or code.
- **Code safety.** Never execute downloaded or public-notebook code. Installing pinned PyPI packages into D's venv is
  allowed. No credentials.

## Deliverable
Write `docs/plans/<stem>-results.md`, commit and push it, then reply to the coordinator with a concise summary.
Include:
1. Branch, pushed SHAs and exact reproduce commands.
2. The configuration, output locations, sha256 hashes and the manifest hash. Commit small data copies (< 1 MB).
3. A results table: denominators, missing rows, verified totals, paired W/T/L, drop-largest, bootstrap interval,
   largest win and loss, and CPU split by phase.
4. Correctness validation.
5. The advance or defer decision and its basis.
6. Negative results, limitations, what can and cannot be concluded, and recommended next steps. Recommend only; do not
   run them.
