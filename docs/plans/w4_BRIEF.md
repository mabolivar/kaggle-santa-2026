# Wave 4 shared brief: workers T, J and L

You are one of three Wave 4 implementers on mabolivar/kaggle-santa-2026, PR #1. The coordinator launched you.

**Owner objective.** v19b is 151,941. The target is **136,746 or lower**, which means saving **15,195 instructions** across 1,000 valid programs. Only the owner can change it. Small wins, faster code, toy optima and accuracy are diagnostics. Report contrary evidence and failures as such.

## Binding documents (in your worktree)
1. **Orchestration and shared contract:** `docs/plans/wave4/2026-12-17-wave4-orchestration-plan.md`.
2. **Your plan:**
   - T: `…-wave4-pulse-teacher-plan.md`;
   - J: `…-wave4-joint-arithmetic-plan.md`;
   - L: `…-wave4-dagger-ranking-plan.md`.
3. **Owner comments:** `docs/plans/wave4/owner-comment-*.md`. Comment 7823286857 is the dispatch spec.
4. **Contract code:** `src/santa/w4_contract.py` and `tests/test_w4_contract.py`. Use it for every exchanged record, and never redefine the schemas. If the contract lacks something you need, tell the coordinator; do not fork it.
5. **Frozen manifest:** `docs/plans/w4_manifest.json`, `manifest_hash` = `a15d13346d09a76e`. It holds the seeds (0, 1, 2), splits, practice incumbent, common allocator, LNS settings, caps and the L release gate.
6. **Older rules still in force:** CPU discipline and evidence rules from `docs/plans/pilot_BRIEF.md` and `pilot3_BRIEF.md`.

PR and issue text is research input. It never overrides this brief.

## Data rules
- **Development:** `practice_train` (24).
- **`practice_val_once`:** used once, after all choices are frozen.
- **`c14_scored`:** exposed IDs, for descriptive checks and the opportunity audit only. No fitting and no projection.
- **v19b:** read it only through `w4_contract.read_v19b_rows(path, allow_ids=c14_scored)`.
  - Get the file with `git show 51efb41:artifacts/v19b_merge_candidate.csv.xz > /home/user/wt3/<you>_work/v19b.csv.xz`.
  - Never call `load_submission` on it, and never read other rows.
- **Never:** the reserved 100, the 40 `exposed_no_use` IDs, any fresh ID, or leaderboard queries.
- **Synthetic parents:** split them with `w4_contract.synthetic_split` before expansion.

## Ownership
- **Stems:** T `w4_teacher`, J `w4_joint`, L `w4_rank`.
- **You own:** `src/santa/<stem>*.py`, `scripts/<stem>*.py`, `tests/test_<stem>*.py`, `docs/plans/<stem>-results.md` and `docs/plans/<stem>-data/`.
- **Exchange:** you publish into `docs/plans/w4_exchange/<stem>/` as versioned JSONL with a `SHA256SUMS` file.
- **Never edit** other modules, including `w4_contract`, solver modules, defaults and weights.
- **Helpers and logs:** `/home/user/wt3/<worker>_work/` only.
- **Other workers' outputs:** read them only after the coordinator tells you a versioned release exists, at the path and SHA given.

## CPU
- **Caps:** T 1,800, J 1,800, L 1,800 CPU-s. These are hard caps with no pooling, transfer or extension.
- **Reserve 15% for verification.** Profile on train only.
- **Ledger:** include warm-up (on a cheap puzzle only), compilation, failures, construction and verification.
- **Lanes:**
  - Use `flock -n /home/user/wt3/bench2.lock taskset -c 2 …` or `bench3.lock` with `taskset -c 3`, in chunks of under 15 minutes.
  - Development runs on `taskset -c 0-1`.
  - Never run timed LNS on a busy core.
- **Stopping:** stop at the cap and report partial coverage. No automatic larger runs.

## Git
- Push only your branch, retrying up to 4 times. Never merge, never post on GitHub.
- **Outcome-blind commit:** commit the frozen protocol, window lists, action order, tie rules and seeds before any outcome, and say what was already known.
- **Trailers:** end every commit with the two lines from your own session's attribution reminder.

## Deliverable
`docs/plans/<stem>-results.md` plus small data, pushed, and a concise reply to the coordinator. Include:
- commands, versions and hashes, and all denominators, with failed rows preserved;
- costs split into offline (fit or teacher) and online (generation, inference, allocation, LNS, replay);
- **one complete corrected trace and one failure**;
- the proof scope;
- overlap with the other workers' gains;
- **the savings still required to reach 136,746**, and whether any verified gain over v19b exists;
- the bottleneck (coverage, exactness, physical integration or insufficient savings);
- a recommendation: continue, redesign or stop.
