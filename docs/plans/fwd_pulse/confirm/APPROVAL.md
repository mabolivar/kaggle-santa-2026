# modA confirmation batches: approval and frozen protocol

**Authority.**
- Owner comments 7859605948 (overnight plan) and 7867218069 (resume confirmation after the scored pass), both on #1.
- The user said in chat that the owner on the PR is in charge.

**Eligible IDs, frozen before any outcome** (`scripts/confirm_run.py eligible()`):
- practice `train_pool` (`docs/plans/rank_manifest.json`, 136 IDs)
- minus sealed sources (val_pool, practice_val_once, reserved_untouched, c14_scored, exposed_no_use)
- minus the 12-parent panel
- minus family `tiny`
- giving 124 IDs, of which the first 120 in ID order are used, in batches of 12.

**Protocol.**
- **Per parent:** A (matched beam) runs once for 30 CPU-s. Then ctrl (A + `value_lns`) and modA (A + `value_lns_sq`) each run 270 CPU-s with seed 1, from the same hash-checked A program.
- **Budget:** each whole worker's rusage CPU must be ≤ its cap, with no tolerance. 4 isolated single-thread workers. Practice CSV only (sha-checked); nothing reads scored files.
- **Batch gating:** a batch starts only if about 30.5 min of expected wall time plus a 15 min reporting reserve fits before 14:52 UTC.
- **Stops:**
  - after 24 pairs, if cumulative net savings (ctrl − modA) are ≤ 0;
  - on any budget breach, failed replay, input/seed mismatch, or output longer than its input.
- **Ledger:** `run/results.jsonl` lets a rerun skip completed rows.
- **Not part of this run:** C, U14–U17, production changes and other work.
