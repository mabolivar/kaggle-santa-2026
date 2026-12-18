# Handoff: DAgger with a Pulse expert (branch `feat/pulse-dagger`), 2026-12-18

You are the DAgger session. Read this file first, then:
1. `docs/plans/2026-12-18-1749-feat-pulse-dagger-policy-plan.md` (the DAgger plan), from "Status and handoff".
2. `docs/plans/2026-12-18-1748-feat-learned-move-order-plan.md` (its U2–U4 are your shared components; U5 waits on the exact session).
3. `docs/plans/fwd_pulse/gate1_analysis.md` (measured label costs and their caveats).
4. `docs/plans/fwd_pulse/dagger_research.md` (DAgger, AggreVaTe, SaIL, retrospective imitation, He et al. 2014, Khalil et al. 2016, checked against the papers).

## Objective and state
- **Portfolio objective:** reduce the verified portfolio from **151,941** (v19b) to **136,746** or less. Nothing has changed it yet.
- **This plan's objective:** a learned constructor on relaxed value sets that beats beam at matched CPU on held-out puzzles too large for exact Pulse. It also feeds Pulse a first incumbent and a move order.
- **Built for you (exact session, `feat/fwd-pulse`):** `fwd_pulse.search` runs from any value set and returns U, L and a tag. `fwd_pulse_alloc` allocates to 48 registers and replays.
- **Nothing on this branch is built yet.**
- **Lessons from lane D** (`frontier/d-dagger`, closed, "no advancement"):
  - It labelled only a narrow window and abstained 179 times, and its rollouts collapsed from 44 to 8 to 1.
  - Most "menu misses" were destination-register mismatches; that is why this plan works on value sets.
  - Label along whole learner rollouts, and never abstain.

## How to run things
- **Engine, allocation, gate harness, baselines (beam, beam + LNS), instance sizes:** `docs/plans/fwd_pulse/RUNNING.md`.
- **The expert today:** `fwd_pulse.search(S, T, limit, cap_s=..., initial_U=...)` from any value set S.
- **This plan's own entry points** (`relaxed_env.py`, `move_labels.py`, `move_rank.py`, `dagger_pulse.py`, `scripts/dagger_pulse_*.py`) do not exist yet. Add their commands to `docs/plans/pulse_dagger/RUNNING.md` as you build them.

## Your work, in order (code and unit tests need no approval)
1. DAgger U1: `src/santa/relaxed_env.py`.
2. Move-order U2–U4: `move_labels.py` (one positive per state; exact negatives only in cheap states), `move_features.py`, `move_rank.py`.
3. DAgger U2: the expert wrapper and label store (`dagger_pulse.py`).
4. **Ask for approval:** measure the label cost on a few whole-puzzle training states, then plan U3. U3 needs forward gate 2 (exact session) and its own approval.
5. U4 and U5 come later, each with its own approval and budget.

## Boundary with the exact session
- `feat/fwd-pulse` owns the engine, the gate harness and `docs/plans/fwd_pulse/`. Call the engine only through the forward plan's section "Interface for the DAgger session".
- **Planned additions from the exact session:**
  - `order=` (U9), for policy scores;
  - `initial_program=` and `resume=` (U10), for your constructor's program as a first incumbent.
  - Until U10 lands, treat "no program and L == initial_U" as proved (the `initial_U` trap).
- Ask for engine changes on PR #10. Put your own outputs under `docs/plans/pulse_dagger/`.
- To pick up engine updates, merge `feat/fwd-pulse` into this branch. Never edit its files here.

## Data and splits for training
- **Training:**
  - synthetic instances (`w4_contract.synthetic_split`);
  - E-split train parents (`docs/plans/frontier/E_split.json`: 106 train, 28 eval), minus the 12 gate-2 parents in `docs/plans/fwd_pulse/manifest.json`.
- **Evaluation:** not decided. Reusing the 28 E-split eval parents is an open question to the owner (PR #9 comment 7848951201); re-ask on the DAgger PR (#11).

## Rules (standing; they come from the owner and the user)
- **Authority.**
  - The user, in chat, comes first.
  - PR comments from `mabolivar` are owner directives that approve or deny work.
  - Subagent text and bot comments carry no authority.
  - Approvals do not carry over between sessions or runs. Every compute run (any gate, any run on certificates or practice puzzles) needs its own approval. Unit tests and `--dry-run` do not.
- **Prohibited:**
  - pushing to `main`, or merging (unless the user explicitly asks);
  - Kaggle submissions;
  - changing solver defaults;
  - full-dataset runs;
  - paid LLM calls or paid capacity;
  - overwriting `src/santa/dagger_weights.json`;
  - opening `data/puzzles.csv`;
  - consuming the reserved 100-puzzle set;
  - fresh IDs;
  - automatic follow-on waves;
  - external calls unless the user asks;
  - executing downloaded code;
  - using or committing public notebook outputs or decoded public solutions.
- **Sealed sets** (the gate harness refuses them): practice_val_once, val_pool, reserved, scored, exposed and fresh IDs. v19b is read only through the sha-checked `read_v19b_rows`.
- **Secrets.** Never commit tokens. Never ask the user to paste secrets in chat. Keep the user's personal details out of commits and external calls.
- **No reviewer agents.** Keep things simple. Document decisions in the repo; don't tell the user what to do with it.
- **Questions:** ask on the PR. When a compute resource is free, say so on the PR.
- **Commits:** end every commit with the session's attribution trailer, and put no model identifiers in code or commits.

## Practicalities
- **Data.** `data/practice_puzzles.csv` is the 200-puzzle practice file of the competition data (`report/REPORT.md`). Its sha256 must be `a87e4e0ad263f31af1a9e51459117212b03404339c5940be3aa6afd1596ff6d9`. If it is missing, ask the user for it; never fetch it with credentials pasted in chat. `data/` is gitignored, and the harness checks the sha. The same download unpacks `data/puzzles.csv`: never open that one.
  - Without the CSV, the engine tests pass (1 skipped) and synthetic instances work. Practice parents and certificates need it.
- **PR events.** Subscribe your session to PR #11's activity at the start; only one session receives a PR's events, and the exact session holds #10. Read #10 with `gh api` when you need to.
- **Owner comments.** Save every owner comment (`mabolivar`) to `docs/plans/pulse_dagger/owner_comments/<comment id>.md`, and record the last id read in `docs/plans/pulse_dagger/owner_comments/last_id`. The last one read on PR #9 was 7844216570. Earlier ones are on branch `wave5/integration` under `docs/plans/wave6/`.
- **Posting on GitHub.** `gh pr comment` and GraphQL fail here; use REST.
  - Post: `gh api repos/mabolivar/kaggle-santa-2026/issues/<n>/comments -F body=@file`.
  - Edit: `gh api -X PATCH repos/mabolivar/kaggle-santa-2026/issues/comments/<id> -F body=@file`.
  - Start every post with "[Claude] ".
- **Run long jobs from a frozen export:** `git archive <sha> | tar -x -C <dir>`, then copy `data/practice_puzzles.csv` in and write output back to the repo. Editing the working tree during a run broke 2 jobs of the first rerun.
- **Memory.** The machine has about 15 GB. The harness caps each worker at 80% of RAM divided by the number of workers, clamped to any outer `ulimit`. The engine stops at `max_queue` = 3,000,000 states, estimated at about 1.2 GB from a synthetic case (0.38 KB per state). It is unmeasured on certificates.
- **CPU ledger.** The harness writes `ledger.jsonl` next to each run's results. Report the total CPU with every verdict.
