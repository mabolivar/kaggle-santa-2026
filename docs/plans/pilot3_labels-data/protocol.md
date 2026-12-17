# D3 protocol (frozen before any repriced outcome)

manifest_hash 39b05cb02807b42c; base pilot3/manifest @ d1e1732; stem pilot3_labels; budget 900 CPU-s hard, everything ledgered.

**Already known at freeze.** The old (squeeze) labels and values of all 59 unique states (pilot D and D2 round files), the D2 R8 rescoring of 33 frozen *student output vectors* on validation (incl. 0121 [1,0,0,0]: 275 -> 256, 0113 anchor 299 -> 297). **No R8 value of any training label state is known.**

**Experiment.** Unique labelled states = (puzzle, action prefix) of every step in `round0_demo.json`, `round{1,2}_pairs.jsonl` of seed 0 (`santa_dagger_pilot-data`) and seed 1 (`santa_dagger_rep-data/seed1`): 160 label rows, 59 unique states, 12 puzzles. Seed-1 demo labels are copies of seed 0 (D2 deviation) and count as repeated labels.
1. Reconstruct each state with `Sim` (K=128, CTRL (6,12,18,24)) by walking the recorded prefix; require recorded state hash and observation to match (atol 1e-6). Otherwise report `unreconstructible`; never substitute another state.
2. Old expert replay: both alternatives forced from the state, completed with the frozen builder (all later decisions = anchor), allocator `squeeze` (`program_of`); smaller verified length wins, ties/equal -> anchor. Compare to the recorded values and labels (mismatch is reported, replayed values are the ones used).
3. R8 repricing of the SAME two completed pools: `rank_schedule.schedule_squeeze` (restarts 40, seed 0) + `check_program`; same tie rule; a missing witness loses to a verified one; both missing -> no label (reported). Allocator id is in every cache key.
4. Metrics (unique states first, then label rows with repeats): old/new costs, strict reversals (old label != R8 label), ties under each allocator, non-anchor labels, regret margins (|v1-v0| under each allocator; R8 cost of the old label over the R8 minimum), distinct puzzles with at least one reversal, split by decision rounds 6/12 vs 18/24. Virtual lengths recorded for each alternative.
5. Frozen processing order (priority if the cap binds, one complete puzzle at a time): 0188, 0052, 0058, 0135, 0023, 0127, 0075, 0012, 0060, 0028, 0180, 0048. Lanes 2 and 3 split this list in order, `flock -n`, chunks < 15 min.
6. Case studies (validation, previously exposed, not training labels, never fitted to, reported separately and only after all training puzzles): practice_0121 states with prefixes (), (1), (0), (0,0), (0,0,0); then practice_0113 prefixes (), (0), (0,0), (0,0,0). Stop before a state when the ledger exceeds 850 CPU-s.
7. Replication recommendation rule (plan): recommend a separate replication only if label corrections recur across puzzles (>= 3 distinct puzzles with a strict reversal) AND are observable before the decision (the reversed state's 15-float observation is distinguishable from non-reversed states). Otherwise report and defer.
8. Training-label changes (this study) are kept apart from D2's rescoring of frozen student outputs.
