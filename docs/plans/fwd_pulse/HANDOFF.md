# Handoff: exact forward Pulse (branch `feat/fwd-pulse`), 2026-12-18

You are the exact Pulse session. Read this file first, then the plan: `docs/plans/2026-12-18-1617-feat-forward-pulse-plan.md`, starting at "Status and handoff".

## Objective and state
- **Portfolio objective:** reduce the verified portfolio from **151,941** (v19b) to **136,746** or less. Nothing on this branch has changed the portfolio yet.
- **Engine:** forward Pulse on relaxed value sets (unlimited registers), fitted to 48 registers afterwards by the frozen allocator. It returns a best program U, a lower bound L and a tag (proved when U = L).
- **Code:**
  - `src/santa/fwd_pulse.py`: engine, U1–U4, U8.
  - `src/santa/fwd_pulse_alloc.py`: allocation and record, U5.
  - `scripts/fwd_pulse_gate.py`: gate harness, U7 and U8.
  - `tests/test_fwd_pulse.py`, `tests/test_fwd_pulse_harness.py`: 57 tests, all passing.
- **Results:**
  - `docs/plans/fwd_pulse/gate1/`: first pass.
  - `gate1_rerun/`: the 10 lost certificates.
  - `gate1_u8/`: the 5 unfinished, on the U8 engine.
  - Read `gate1_analysis.md` for the findings.
- **Scripts:** the verification and run scripts used so far are in `docs/plans/fwd_pulse/tools/`, with a README.
- **How to run each algorithm and the size of each instance set:** `docs/plans/fwd_pulse/RUNNING.md`.

## Your work, in order
0. **Owner's A2/A1 experiment: DONE 2026-12-19** (user-approved, 5 CPU-min per puzzle per experiment). Verdict in `a1a2/VERDICT.md`, posted on #10 (comment 7858621013):
   - **A2:** ranked DFS lost to beam on all 12 parents (592 against 538 writes), so A2 stops. The g+h ranking beat recipe order inside DFS by 12 writes.
   - **A1:** both orders returned the seed on all 12 parents (12 ties); the one-write unlock ranking was inert.
   - No portfolio change and no DAgger label change. The rest of the original item follows for reference.

   Original item: **Owner's next experiment (2026-12-19), design only, no run authorized:** comment 7857388132 on PR #1, saved in `owner_comments/7857388132.md`. Do A2 first, then A1:
   - **A2:** a matched backward DFS against beam inside `target_pulse`.
   - **A1:** a forward DFS with `decide` off, comparing helper ranking by targets unlocked against numerical order.
   - It takes precedence over the order below. Every run needs a separately authorized window.
1. **Gate 1 rerun on the U8 engine.** Ask for approval first on the exact Pulse PR (#10): the 5,430 tiny cases (about 1 CPU-min) plus the 66 certificates, ceiling 5.5 CPU-h, expected under 1.5 CPU-h. It puts all of gate 1 on one engine.
2. **U9.**
   - Implement the ordering hook (code and unit tests, no approval needed).
   - Then ask for approval for the decide-budget baseline and oracle-headroom runs: ceiling 9.5 CPU-h.
   - **Run the baseline first.** The "181 calls → about 1" headroom claim is unverified until it is beaten.
3. **U10:** warm start (`initial_program=`) and checkpoint/resume. Code and tests.
4. **Gate 2: done (2026-12-18), and FAILED** (`gate2/VERDICT.md`). Pulse 587, beam 532, beam + LNS 457 total writes, 0 proofs. Move U10 (warm start from the beam + LNS program) ahead of U9.
5. **U11:** only if U9 or gate 2 shows that the bound side is the bottleneck (see practice_0187@188).

## Boundary with the DAgger session
- The DAgger session works on `feat/pulse-dagger`, which is stacked on this branch.
- It may call the engine only through the plan's "Interface for the DAgger session", and it requests engine changes on this branch's PR (#10).
- You own every file under `src/santa/fwd_pulse*.py`, `scripts/fwd_pulse_gate.py` and `docs/plans/fwd_pulse/`.
- Do not edit `docs/plans/2026-12-18-1749-*` or `docs/plans/2026-12-18-1748-*`: the DAgger session owns them.
- When you change the interface, say so on both PRs.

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
- **PR events.** Subscribe your session to PR #10's activity at the start; only one session receives a PR's events. Save every owner comment (`mabolivar`) to `docs/plans/fwd_pulse/owner_comments/<comment id>.md`, and record the last id you read in `docs/plans/fwd_pulse/owner_comments/last_id`. The last owner comment read on PR #9 was 7844216570. Earlier owner comments are saved on branch `wave5/integration` under `docs/plans/wave6/owner-comment-<id>.md`.
- **Posting on GitHub.** `gh pr comment` and GraphQL fail here; use REST.
  - Post: `gh api repos/mabolivar/kaggle-santa-2026/issues/<n>/comments -F body=@file`.
  - Edit: `gh api -X PATCH repos/mabolivar/kaggle-santa-2026/issues/comments/<id> -F body=@file`.
  - Start every post with "[Claude] ".
- **Data.**
  - `data/` is gitignored. `data/practice_puzzles.csv` must have sha256 `a87e4e0ad263f31af1a9e51459117212b03404339c5940be3aa6afd1596ff6d9`; the harness checks it.
  - It is the 200-puzzle practice file of the competition data (`report/REPORT.md`; download recipe in the root `HANDOFF.md`, section 2). If it is missing, ask the user for it; never fetch it with credentials pasted in chat.
  - That download also unpacks `data/puzzles.csv`. Never open that file.
  - **Without the CSV** (checked from a clean `git archive` of this branch): the 57 tests give 56 passed and 1 skipped (`tests/test_fwd_pulse_harness.py`, a practice-data test), and `--gate 1 --dry-run` on tiny cases works. Certificate runs (`scripts/e_frontier.py instance()`) and gate 2 need the CSV.
- **Run long jobs from a frozen export:** `git archive <sha> | tar -x -C <dir>`, then copy `data/practice_puzzles.csv` in and write output back to the repo. Editing the working tree during a run broke 2 jobs of the first rerun.
- **Memory.** The machine has about 15 GB. The harness caps each worker at 80% of RAM divided by the number of workers, clamped to any outer `ulimit`. The engine stops at `max_queue` = 3,000,000 states, estimated at about 1.2 GB from a synthetic case (0.38 KB per state). It is unmeasured on certificates.
- **CPU ledger.** The harness writes `ledger.jsonl` next to each run's results. Report the total CPU with every verdict.
