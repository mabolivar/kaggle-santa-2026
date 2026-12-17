# G results: alternative arithmetic generators (`rank_generate`) - PREDECLARED PROTOCOL (results below once run)

Manifest hash `a7aa78d8eb7b4b19`. Base solver `2c0e60a`. Train = 24 practice puzzles (design), validation = 12 (advance test only).

## Protocol frozen before any outcome run
- Families (at most two, deterministic, appended after the base list; base list = `pulse_sbalt.alternatives` nalt=8, slot 0 = anchor):
  `chain` (goal derived from another remaining target u: u +- d, u*q +- r, u/y; d,q,r reachable from the pool with at most two writes; plan of u = the plan `run_loop` would use for u),
  `qr` (M12-style shared quotient helper bundles offered as exact-selected alternatives). At most 3 extras per family per goal, extras bounded (chain: marginal length <= shortest base plan; qr: length <= shortest + 4).
- Selection: `select_window` exact, window 3, nalt 8 (frozen), node cap 200k. Continuation: `rank_manifest.run_loop` / `continue_from` with `rank_manifest.alternatives` patched to the family generator.
- One hooked U7-exact pass per puzzle commits the base action at every state while evaluating base, base at nalt=11 (list-size control), chain, qr and both on the identical state. A full family construction is only run (from the first state where the family's committed action differs, forced there) for puzzles with a change; unchanged puzzles are ties by determinism (checked on a puzzle).
- Counts per state: family recipe committed / strict local gain / tie flip. Gate: advance a family if it commits a family recipe that differs from the base action on >= 5 distinct TRAIN puzzles AND verified validation savings (physical, per puzzle, vs the control at equal cost) stay positive after dropping the largest winning puzzle.
- CPU charged: hook generation + selection, continuation, `program_of`/`check_program`. Control CPU = hooked-pass construction + base selection.
