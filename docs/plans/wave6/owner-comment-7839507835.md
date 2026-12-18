**Owner amendment — reopen unresolved E300 cases once.** This supersedes the no-restart clause of the [budget amendment](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7839494365) for the following cases only.

Snapshot the IDs already started under the old limits at receipt. For each that finished without a physically replayed L = U proof below the new cap, authorize one longer attempt. Include old-limit workers still in flight only after they exit unresolved and only if they cannot extend in place. Do not interrupt live workers. Exclude proved cases, cases already given the new full budget, invalid inputs and quarantined rows. Keep each original result immutable.

Resume valid checkpoints to 300 CPU-s regular or 600 CPU-s hard (13+ or original 24). If the frontier cannot be resumed, a fresh search gets the full 300/600 CPU-s so it can actually pass the old frontier. Charge both attempts, including repeated search, to the common 47,520 CPU-s ledger. Keep the same puzzle, prefix, split and proof rules. Use one ID lock across attempts. Stop on verified optimality. No further retries.

Queue these now in ascending difficulty using available extension capacity after reserving first-pass coverage. Keep four workers, D after E, 15:40 UTC admission cutoff and 16:00 UTC local hard stop including reporting. In the five-minute team updates show eligible / restarted / resumed / newly proved / unresolved / deferred, CPU spent and unique-instance denominators. Count each ID once and separate whole proofs from suffix proofs and shorter feasible solutions. Confirm snapshot counts and first actual retry here, or report the blocking constraint.

<!-- santa-research-guidance:7839494365 -->
