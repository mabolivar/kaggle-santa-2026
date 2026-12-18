# Lane E (santa-pr1-frontier-dagger-v1): E300 exact-Pulse frontier, final results

These are practice development results only. They make no score claim and no progress claim toward 136,746. They also make no cutoff claim for whole non-tiny puzzles, because none of those ran.

**Directive and amendments.** 7838862482 §E, plus 7838876145, 7838909230 (E300), 7839104377 (persistence), 7839494365 (300/600 caps), 7839507835 (one retry), 7839621002, 7841179623, 7841256666 and 7841334013 (drain).

**Freeze.** Commit b8bbfb9. E_manifest.json has sha256 66cf49bb...438ef and is unchanged.

**Run.** Searches ran from 11:32 to 13:19 UTC on cores 0-3, one pinned single-threaded process per core, each capped at 2.5 GiB address space. Owner 7841334013 stopped new claims at 13:10:53 UTC. The 4 live searches then drained under their assigned caps. Unstarted rows are DEFERRED, not timeouts.

**Engine and proof rule.** Each search is pulse_scale.run_one with the unchanged exact relaxed oracle (helper_pulse._Search) and kmax = U-n-1. A proof needs both of the following:
- a legal physical replay with U == L. The replay uses check_program on the ORIGINAL puzzle: the immutable prefix plus the suffix, mapped to the actual registers.
- the admissible relaxed lower bound, which excludes every shorter length.

A residual proof never counts as a whole-puzzle proof.

**Cohorts.**
- W: 134 eligible whole puzzles, 14 tiny and 120 non-tiny. The exclusions were:
  - 2 tiny puzzles at a validation index
  - 48 in val_pool
  - 9 completed in P
  - 3 debug puzzles
  - 4 sealed internal checks
- R: 166 builder-trajectory residuals from 127 parents.
- The split is by parent: 106 train, 28 eval.

**Disclosures.**
- The builder U replay ran on the 7 debug/sealed parents before their exclusion arrived. No search ran on them.
- The runner was edited after the freeze, only for persistence, collection, the amended caps and retries. The search path did not change.
- At each switchover, old worker parents were stopped between claims. Their in-flight searches were adopted, with CPU taken from the child's own process_cpu_s.
- From 11:56 to 12:19 UTC, a bug in the durability check held back 17 eligible retries. Some band 5-6 first-pass work ran ahead of them.
- For practice_0175, the alternative witness from virtual_registers was never retained. It stays unobserved and was not rerun.

## Reconciliation
manifest 300; first-pass rows 125; not run 175; unknown ids 0; retry rows 24; rows without path record: first 0 [], retry 0; quarantined 0
not run (first pass): practice_0114@39, practice_0112@103, practice_0124@186, practice_0082@196, practice_0071@151, practice_0095@217, practice_0084@143, practice_0102@261, practice_0191@277, practice_0144@96, practice_0020@94, practice_0150@172, practice_0146@24, practice_0156@84, practice_0148@146, practice_0066@87, practice_0127@167, practice_0068@169, practice_0166@27, practice_0014@116, practice_0008@222, practice_0136@33, practice_0015@181, practice_0088@177, practice_0091@189, practice_0182@181, practice_0178@69, practice_0198@21, practice_0159@11, practice_0198@16, practice_0170@3, practice_0006@8, practice_0170, practice_0027@159, practice_0159, practice_0006, practice_0024, practice_0196@101, practice_0088@162, practice_0198, practice_0151@268, practice_0146, practice_0118, practice_0166, practice_0136, practice_0114, practice_0026@91, practice_0099@67, practice_0130@42, practice_0160@108, practice_0163@178, practice_0116, practice_0004@45, practice_0178, practice_0107@34, practice_0043@42, practice_0156, practice_0080@15, practice_0066, practice_0130, practice_0108, practice_0144, practice_0020, practice_0138@224, practice_0131@105, practice_0080, practice_0112, practice_0192, practice_0011, practice_0168, practice_0107, practice_0004, practice_0186, practice_0063, practice_0032, practice_0152@28, practice_0079, practice_0036, practice_0022, practice_0010, practice_0099, practice_0043, practice_0200, practice_0014, practice_0155@13, practice_0030, practice_0196, practice_0134@58, practice_0083, practice_0155, practice_0026, practice_0084@11, practice_0126, practice_0086, practice_0180, practice_0143, practice_0090, practice_0194@88, practice_0152, practice_0084, practice_0148, practice_0067, practice_0071, practice_0132, practice_0092, practice_0160, practice_0031@35, practice_0042, practice_0147, practice_0023, practice_0115, practice_0127, practice_0040, practice_0068, practice_0027, practice_0150, practice_0134, practice_0088, practice_0019, practice_0139, practice_0096, practice_0074, practice_0187, practice_0015, practice_0182, practice_0124, practice_0131, practice_0188, practice_0091, practice_0031, practice_0104, practice_0044, practice_0082, practice_0122@88, practice_0016, practice_0184, practice_0164@13, practice_0087, practice_0194, practice_0095, practice_0064, practice_0164, practice_0002, practice_0163, practice_0035, practice_0008, practice_0119, practice_0110, practice_0078, practice_0195, practice_0070, practice_0142, practice_0162, practice_0171, practice_0183, practice_0003, practice_0190, practice_0199, practice_0167, practice_0102, practice_0034, practice_0062, practice_0176, practice_0122, practice_0191, practice_0151, practice_0076, practice_0154, practice_0100, practice_0179, practice_0135, practice_0055, practice_0138, practice_0018, practice_0054

## Proofs by cohort, tier and band (each ID once; physical replay with L == U)

| cohort | tier | band | N | run | proved total | trivial | certified incumbent | newly shorter | proved in attempt 1 | proved in retry | unresolved | not run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| W | tiny | 0 | 4 | 4 | 4 | 4 | 0 | 0 | 4 | 0 | 0 | 0 |
| W | tiny | 1-2 | 9 | 9 | 9 | 0 | 8 | 1 | 9 | 0 | 0 | 0 |
| W | tiny | 3-4 | 1 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 0 |
| W | nontiny | 13+ | 120 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 120 |
| R | tiny | 0 | 2 | 2 | 2 | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| R | tiny | 1-2 | 6 | 6 | 6 | 0 | 6 | 0 | 6 | 0 | 0 | 0 |
| R | nontiny | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| R | nontiny | 1-2 | 22 | 22 | 22 | 0 | 22 | 0 | 22 | 0 | 0 | 0 |
| R | nontiny | 3-4 | 27 | 27 | 21 | 0 | 21 | 0 | 16 | 5 | 6 | 0 |
| R | nontiny | 5-6 | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 27 | 0 |
| R | nontiny | 7-9 | 27 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 26 | 1 |
| R | nontiny | 10-12 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 27 |
| R | nontiny | 13+ | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 27 |

## Per cohort and attempt: tier reached unresolved, late proofs, truncations

| cohort | attempt | rows | proved | proved after 120 s | proved after 300 s | unresolved at cap 120 | at 300 | at 600 | other cap | unresolved budget-truncated | unresolved full-cap timeouts | relaxed opt without physical match |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| W | 1 | 14 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| R | 1 | 111 | 47 | 1 | 0 | 24 | 32 | 8 | 0 | 0 | 64 | 0 |
| R | 2 | 24 | 5 | 5 | 0 | 0 | 19 | 0 | 0 | 0 | 19 | 0 |

Retry snapshot 2026-12-18T11:51:20+00:00: started 88, retry rows 24, newly proved 5, unresolved 19, resumed 0 (all fresh), retry CPU 6692.9

## Retries (one fresh attempt each)

Retry proofs: 5 / 24 retried (all retried instances are residuals: True)

| band | retry-eligible at snapshot or after in-flight exit | retried | retry proofs |
|---|---|---|---|
| 3-4 | 11 | 11 | 5 |
| 5-6 | 13 | 13 | 0 |

Retry-derived transitions: train 20, eval 5

## Frontier
- hardest W proof: practice_0103 (band 3-4, U-n=4, n=2, L=U=5, attempt 1, 0.11 CPU-s, newly_shorter_proven)
- hardest R proof: practice_0118@33 (band 3-4, U-n=4, n=2, L=U=6, attempt 1, 1.33 CPU-s, newly_certified_existing_incumbent)
- easiest open R: practice_0031@196 (band 3-4, U-n=4, n=1, L=4, U=5, cap 120.0, cpu_timeout)

Distinct newly shorter proven programs: 2: practice_0175 5->4 (W), practice_0103 6->5 (W)
Shorter feasible but unproved: 0 []

## Distinct eligible TRAIN parents with certified labels (E_transitions.jsonl)

| band (of instance) | whole (initial-state) parents | late-suffix parents | whole transitions | suffix transitions |
|---|---|---|---|---|
| 0 | 3 | 1 | 4 | 1 |
| 1-2 | 7 | 16 | 24 | 41 |
| 3-4 | 0 | 17 | 0 | 78 |
| all | 10 | 34 | union 43 parents | |
Eval parents with labels (not for fitting): 12

## Timeout interpretation (unresolved rows, per attempt)

Required budget = kmax = U-n-1 (excluding helper budgets 0..kmax proves L = U). 'excl' = deepest fully excluded budget; missing depths = kmax - excl. Interruptions (cpu_timeout, incl. truncated caps) are kept apart from relaxed optima without a physical match.

| cohort | band | attempt | stop | rows | truncated cap | mean excl | mean kmax | min missing | median missing | max missing | mean nodes | mean cache hits | mean CPU-s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R | 3-4 | 1 | cpu_timeout | 11 | 0 | 2.0 | 3.0 | 1 | 1 | 1 | 1132.6 | 0.0 | 120.1 |
| R | 3-4 | 2 | cpu_timeout | 6 | 0 | 2.0 | 3.0 | 1 | 1 | 1 | 2105.2 | 0.0 | 300.1 |
| R | 5-6 | 1 | cpu_timeout | 27 | 0 | 2.4 | 4.4 | 1 | 2 | 3 | 4229.6 | 573.1 | 257.9 |
| R | 5-6 | 2 | cpu_timeout | 13 | 0 | 2.4 | 4.1 | 1 | 2 | 2 | 2659.8 | 0.8 | 300.1 |
| R | 7-9 | 1 | cpu_timeout | 26 | 0 | 2.7 | 7.3 | 3 | 5 | 6 | 3299.7 | 1.1 | 346.2 |

W: first-pass proofs 14, best-across-attempts proofs 14 of 134 frozen IDs (per-ID list: E_by_instance.jsonl)

R: first-pass proofs 47, best-across-attempts proofs 52 of 166 frozen IDs (per-ID list: E_by_instance.jsonl)

## CPU by phase (s)
{'accept': 0.4, 'prep_freeze': 0.2, 'prep_incumbents': 1089.8, 'prep_tests': 80.0, 'progress': 2.9, 'replay_certify': 0.5, 'report': 0.2, 'search': 24626.8, 'worker_overhead': 0.4} total 25801.1; search 24626.8 of 47,520

Handoff seal: docs/plans/frontier/E_handoff_seal.json (E_transitions.jsonl sha256 78a23fb8b728080a3321219d37b5ad28a43ca711005d2340bed4bb94839782a2; 195 transitions; 0 quarantined).
