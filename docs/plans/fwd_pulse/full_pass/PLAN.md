# Full scored pass: design record (owner comment 7859624954 on #1)

**Authority.**
- Owner comment 7859624954 authorizes one frozen production pass over the 1,000 supplied scored instances, for submission preparation only.
- The user said in chat on 2026-12-19 that the owner on the PR is in charge while they are away.
- The Kaggle upload is held for explicit release. No training, tuning, scored retries or leaderboard feedback.

**Validated inputs** (`scripts/full_pass.py validate`, before any search):

| Input | Check |
|---|---|
| `puzzles.csv` | sha256 b0c70d849eca…; 1,000 unique IDs, matching the template |
| `sample_submission.csv` | sha256 5b9d3ba58b58…; header `id,program`; IDs in sorted order |
| Baseline v19b | `artifacts/v19b_merge_candidate.csv.xz` at 51efb41; decompressed sha matches `V19B_SHA256` (1165276f…); all 1,000 programs replay; total 151,941 |

## Configuration rule, fixed before the screen results were read
- A practice LNS treatment qualifies if it beats the shared control (A + LNS) at the end of its 270 s with zero regressions and positive savings after dropping its largest win. The treatments are C + LNS and A + modified LNS.
- If both qualify, the one with the larger net saving is used; a tie goes to C + LNS. The two changes are not combined.
- If neither qualifies, the pass uses the established beam + value LNS (initializer A, `value_lns`).

## Per ID
- One forked single-thread worker per ID, at most 4 at once.
- The frozen initializer builds a program in 30 CPU-s.
- The frozen LNS (seed 1) then runs from the pool {constructed program, validated incumbent} with two lineages: half the time on the shorter one, the rest on the other.
- The cap is 120 process CPU-s per ID, including setup and verification. The LNS deadline keeps 6 s of headroom, and an ITIMER_PROF hard stop fires at 119 s. A wall stop (ITIMER_REAL) is set at 180 s.
- A program is kept only if it replays physically and is strictly shorter than the incumbent. Otherwise the incumbent is kept.
- **Statuses:** improved, unchanged, timed_out, error and unattempted. Only improved and unchanged rows count as searched.

**Durability and coverage.**
- `ledger.jsonl` is appended and fsynced per ID.
- A restarted run skips every ID already in the ledger, so nothing is duplicated.
- No new job starts after the dispatch deadline. At 120 s per ID, 1,000 IDs on 4 workers take about 8.3 h.
- **Deadlines:** hard stop at 14:52 UTC, at least 30 min reserved for assembly and verification, dispatch deadline 14:00 UTC.

**Assembly.**
- For each ID, take the improved program if it replays strictly shorter, otherwise the incumbent.
- Write `submission.csv` in template order and check the header, coverage, uniqueness and order.
- Independently replay and score the whole serialized file with `score_submission`.
- Report the SHA-256, the verified total, improvements against 151,941, and the gap to 136,746.

**Artifact location.**
- The file stays in the implementation workspace (`/home/user/wt3/fullpass/out/`) and is not committed to this public repository.
- The baseline is preserved unchanged.
