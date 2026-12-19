# CG-1 allowlist check (owner comment 7873188429, step 1): shortfall of 1, stopped

**Source:** the 24 unchanged `ctrl` outputs in `docs/plans/fwd_pulse/confirm/run/results.jsonl` at 59b8e28, blob 2cd5d1677ea5afad57b81e997e6d09051280e68a. The gate manifest is untouched. No allowlist was frozen, no code was written and nothing was run.

## Exclusions, applied in order

| Exclusion | Removed |
|---|---|
| Sealed: rank `val_pool`; w4 `practice_val_once`, `reserved_untouched`, `c14_scored`, `exposed_no_use`; scored; rank `final_scored` | 0 (the confirmation population rule had already excluded them) |
| Prior triplets (the 12-ID gate 2 panel) | 0 |
| Teacher evaluation: w5 `parents.dev_split.dev_eval`; pilot3 / pilot `practice_val`, `val_case_studies_D3` | **1: practice_0023** (w5 dev_eval) |
| Teacher training splits (w4/pilot3 `practice_train`, w5 `dev_split.fit`): 0007, 0012, 0028 | not excluded; these are training splits, not evaluation |

That leaves 23 eligible IDs.

## U17 priority (owner 7867008059)

**Rule:** the 12 longest eligible development IDs outside the triplets, with a common valid start and at least 2 distinct archived donors, ordered by descending incumbent length then ID.

**Existing inventory:** every one of the 23 IDs has a common valid start (the confirmation A program, which ctrl and modA both took as input; `input_sha` matches) and 2 distinct donors (the ctrl and modA programs differ for all 24). So all 23 qualify for U17. The incumbent is min(ctrl, modA) replayed writes.

**U17 takes 12:** 0018 (360), 0034 (316), 0003 (294), 0035 (274), 0002 (268), 0008 (254), 0012 (246), 0028 (223), 0031 (212), 0016 (211), 0015 (201), 0019 (182). This reservation is unresolved, because U17 is blocked and no option has been chosen, so these IDs are excluded from CG-1.

## Remaining for CG-1: 11, one short of 12

By ctrl replayed writes, then ID: 0027 (171), 0026 (125), 0010 (117), 0022 (116), 0032 (115), 0014 (113), 0030 (113), 0004 (106), 0011 (97), 0020 (89), 0007 (79).

**Result:** a shortfall of exactly 1. Per step 1, I stopped without substitution or regeneration, and no implementation or run was started.

**Reading that would change this (owner decision, not assumed):** if U17's "eligible development IDs" means the original gate allowlist only, none of these 23 IDs is U17-eligible and all 23 stay available to CG-1. The 12 longest would then be 0018, 0034, 0003, 0035, 0002, 0008, 0012, 0028, 0031, 0016, 0015 and 0019. I did not adopt this reading, because the directive says to apply U17 priority using the existing inventory.
