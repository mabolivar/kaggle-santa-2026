# Wave 5 T: exact Pulse macro-action teacher (results, in progress)

Branch `wave5/teacher`. Stem `w5_teacher`. Code `src/santa/w5_teacher.py` (ProofTeacher, HSolver, physical_tiny_labels),
tests `tests/test_w5_teacher.py`, ledger `docs/plans/w5_teacher-data/ledger.jsonl`.

## Frozen sampling rule for L's actual student states (written BEFORE labelling)
Source: L's `probe_traces.jsonl` (wave5/learn @ 0188243), 111 ordinary `chooser='student'` decision records on
practice_0038 (9), practice_0058 (64), practice_0106 (38), copied to `docs/plans/w5_teacher-data/l_probe_traces_src.jsonl`.
States are rebuilt by replaying the chosen plans from `root_state` in integer step order; `state_key` must equal the
record's (a mismatch is a `transfer` failure, counted).
Strata by number of remaining targets: `le3` (<=3), `4to8`, `gt8`.
1. Pre-decision menu (the menu the student saw, as recorded) is labelled for EVERY state in `le3` and `4to8`, and for
   `gt8` states with `step % 8 == 0`.
2. Fresh menu at the student's actual successor (GroupGenerator, `menu_max` 8, via `w5_loop.checked_menu`) is labelled
   for the fixed subset of states with `step % 2 == 0` among those labelled in 1, whose successor is not done.
3. Caps (unchanged from v0): helper-oracle solve cap 2.0 CPU-s (0.4 for a successor when the parent has no witness),
   kmax 8, group_max 4, full_max 3, singleton-group fallback for plans that mention the baseline target.
4. No retries, no extra seeds, no cap changes after seeing outcomes.
Metrics: coverage = fraction of labelled plans EXACT or BOUNDED-separated (informative: regret_lo > 0 or regret_hi <
the structural bound), per stratum and per scope/status; strict preferences = ordered pairs (a, b) in one menu with
regret_hi(a) < regret_lo(b); student error = chosen plan with some alternative whose regret_hi < the chosen regret_lo;
regret>1 = rows with certified regret_lo >= 2 or EXACT >= 2.
