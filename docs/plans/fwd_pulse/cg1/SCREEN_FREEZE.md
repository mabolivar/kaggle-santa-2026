# CG-1 screen: frozen before outcomes

**Authority:** owner comments 7873188429 (directive) and 7874255718 (11-ID amendment) on #1.

**Code:**
- `src/santa/cg1_cover.py`: the hybrid local physical cover. Its docstring is the frozen specification.
- `scripts/cg1_run.py`: the runner, with frozen IDs, arms, cap, seed and gates.
- `tests/test_cg1_cover.py`: fixtures.
- The commit is the one that adds this file. The run uses a `git archive` export of that commit.

**Parents:** these 11 IDs, in the owner's order: 0027, 0026, 0010, 0022, 0032, 0014, 0030, 0004, 0011, 0020, 0007.
- **Source:** unchanged ctrl outputs from `confirm/run/results.jsonl` at 59b8e28, git blob 2cd5d167…, read from git and checked against that blob.
- **Hashes and replay:** each output is hashed individually (SHA-256 of its compact JSON serialization; the hashes are in `screen_precheck_config.json`) and replayed with `check_program` against its archived length.
- **Total:** 1,241 writes.

**Exclusions:** practice_0023 (teacher evaluation), the 12 U17 reservations (unresolved) and all sealed sets.

**Arms:** lns (unchanged `value_lns`, continued from the control), fixed and adaptive.
- **Runs:** each arm once per parent, seed 1, from identical control bytes. 33 cells.
- **Budget:** 120 process CPU-s whole-worker cap per cell, covering setup, solver, decode and replay, with no tolerance and 6 s headroom. At most 3,960 CPU-s.
- **Workers:** 4, single thread. Numba is compiled in the parent.

**CG-1 settings (identical in fixed and adaptive):**
- obligations per window 4–10; window length 4–20 writes; disjoint windows tiled from position 0;
- 40 oracle calls per window; ≤ 2 helpers; 0.05 s per call;
- ≤ 8 hub proposals;
- tie-break: larger mask, then smaller integer.

**Arm-specific pricing:**
- fixed: rewards H/n per obligation.
- adaptive: HiGHS cover-LP duals, re-solved after every call.

**Recovery and fallback:** exact cover DP. The original interval is kept on ties or failures, and the unchanged program is kept for windows not reached before the CPU deadline.

**Gates passed before launch:**
- fixtures: 5/5;
- reach 99.27% of parent writes (≥ 3% required);
- archive blob matched;
- 11/11 replays matched;
- ledger empty.

**Comparison thresholds (unchanged from 7873188429).** Adaptive must:
- save ≥ 3% against lns;
- win ≥ 3 IDs against lns;
- beat fixed;
- stay positive against both lns and fixed after removing its strongest win.

**Stops:** budget breach, input mismatch, invalid or longer output, or an incomplete worker. No retries, tuning or expansion.

**Hard stop:** local cutoff 22:15 UTC, with closeout 22:15–22:30.
