# R5 rank_physical: physical allocation cost of construction decisions (pilot)

Status: **pre-registration** (written and committed before any pilot outcome was computed; results follow below in
later commits).

## Pre-registration (frozen before pilot outcomes)

Development used only `practice_0039` (tiny) and `practice_0004` (train_pool, not a pilot ID).

- **Inputs.** Manifest `5748e84942a8603d`, solver 27d340a, pilot_train (24), snapshots at the manifest's sampled
  decisions on the anchor trajectory (state hashes checked against `exchange/r0_states.jsonl`).
- **Arms (whole programs, fixed DAG).** anchor K=128 (`run_loop(K=128, nalt=1)`), U7-exact K=128 (`nalt=8,
  mode="exact", window=3`, 200k node cap), anchor K=96, U7-exact K=96. Each squeezed by `virtual_registers.squeeze`
  and re-checked with `check_program`. Logged per program: `len(pool.defs)`, required closure, exact-fit flag, the
  realise order that fitted, peak live (an exact mirror of `path_relinking.emit`: `emit` succeeds iff peak <= 48,
  tested), physical length, extra writes (physical - closure) and rebuilds.
- **Retry controls (per arm, all retries charged).** `K128` alone; `cond96`: build 96 only after a non-exact 128
  squeeze, keep the shorter valid; `both`: always build 128 and 96, keep the shorter valid (ties -> 128);
  `P46` (the deterministic pressure rule): build 96 when the 128 squeeze is non-exact **or** its fixed-DAG peak live
  (min over the realise orders) is >= 46; keep the shorter valid.
- **Fork candidates.** At each snapshot: anchor action; U7-exact action (mirror of run_loop's nalt=8 branch, tested
  to reproduce run_loop's next state); near-tied alternatives = `pulse_sbalt.alternatives` slots 1 and 2 (slack=2,
  its own order). Deduplicated by canonical recipe (`rank_manifest.action_defs`), not by value set. The anchor
  action's outcome is the full anchor program (zero-intervention fork, tested by R0). Every other candidate is
  completed with the **anchor continuation** (`nalt=1`, K=128), squeezed and checked.
- **"Virtual cost".** Two notions, both logged: local new writes of the action, and the completed closure size.
- **Fork-level rules judged on physical outcomes (paired vs the anchor action).**
  - `VR`: fewest local new writes; ties -> order (anchor, u7, alt1, alt2).
  - `U7`: the U7-exact action.
  - `PR` (pressure rule): anchor, unless the anchor's prefix peak after the action (`emit` mirror over the pool's
    existing definitions plus the action, pos order) is >= 44; then the candidate minimising (prefix peak after,
    new writes, order).
  - Hindsight minimum over the candidates: upper estimate only, never a gate input.
- **Decomposition.** Δphysical = Δclosure (DAG change caused by the fork) + Δ(physical - closure) (allocation).
- **Features (pre-decision only).** new_writes, new_helpers, targets_hit, added_deps, old_defs_reused, max_fanout,
  critical_depth, max_operand_age, live_now, prefix_peak, prefix_peak_after, pressure_gap (48 - prefix_peak_after),
  rem_after, defs_before. Closure, exact-fit, physical, extra writes, rebuilds and peak are in `labels` only.
- **Spend order and truncation.** Families interleaved (independent, mixed, multiplicative, shared; manifest order
  within a family). (1) fixed-DAG arms for all 24, (2) the stress screen below (240 CPU-s), (3) forks until the
  ledger reaches ~1650 CPU-s, (4) U7-exact K=96 with what remains (dropped first; the `both` control on the U7 arm is
  then reported as missing coverage). Hard stop at 1800 CPU-s summed over the bench lanes.
- **Stress screen (coordinator decision).** `train_pool` minus pilot_train and pilot_val, ordered by (max target bit
  length descending, sha256('rank-r5-stress:'+id)); anchor K=128 squeeze until 240 CPU-s are spent. Non-exact IDs
  form the "stress-selected (train_pool)" subset, reported separately; the 24-puzzle pilot is the primary denominator.
- **Gate (plan, frozen).** Teacher to R6: >= 5 distinct training puzzles with an actionable change and paired
  completed-program savings still positive after dropping the largest winning puzzle, for a deployable or
  predeclared rule (VR, U7, PR, P46) judged on physical outcomes. Wins are counted per puzzle (forks of one puzzle
  are aggregated by summing paired deltas over its states).
