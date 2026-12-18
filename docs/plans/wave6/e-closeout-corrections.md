# E closeout corrections (owner 7841648315)

E is closed; D and X are unchanged. These are reporting-only corrections. Nothing was regenerated, rerun or restarted. Sources: frontier/e-pulse-tiers @ 52a1d1c (sealed) and 333fa5a.

## 1. Proofs after 300 s: one first-pass completion

`practice_0076@297` (R, band 3–4, eval split, first pass, no retry):

| field | value |
|---|---|
| cap | 600 s (hard tier) |
| elapsed CPU at stop | 396.45 s (certificate) / 396.52 s (result row) |
| first proof time | **between 120 s and 396.45 s, not observed more precisely** |
| checkpoints | lower bound 4 at 5 s, 30 s and 120 s; 5 = U at stop (the recorded checkpoint keys are 5, 30, 120, 600; there is no 300 s key) |
| stop | `exhausted_search`: helper budgets 0..3 exhausted, L = U = 5, certified 11:43:02 UTC |

For this proof, L reaches U only when the final helper budget is exhausted, so the proof time is the stop time. No earlier proof timestamp exists. The correction:

- R first pass: **1 proof after 300 s** (0076@297, 396.45 s). That same proof is also the single proof after 120 s in the cumulative count.
- The retry row is unchanged: 0 proofs after 300 s, because retries were capped at 300 s.
- E's report said "1 proof came after 120 s and none after 300 s"; that line should read "1 after 120 s, of which 1 after 300 s".

## 2. Improvement records: two distinct programs

The acceptance reader counted `feasible_improvements_ok = 3` in the whole scope. I grouped the retained records in `E_paths/<id>.json` by parent, attempt, allocator and program hash. All are measured against the original incumbent (U_in).

| parent | attempt | allocator | length | suffix retained | program | counted by reader |
|---|---|---|---|---|---|---|
| practice_0175 (U_in 5) | 1 | virtual_registers.squeeze | 4 | **no** ("physical schedule not retained; not rerun") | unknown | no (no suffix to replay) |
| practice_0175 | 1 | rank_schedule.schedule_squeeze | 4 | yes | `-1,0,0 / *0,0,2 / *0,1,1 / +0,1,1` | yes |
| practice_0103 (U_in 6) | 1 | virtual_registers.squeeze | 5 | yes | `/0,0,1 / +1,1,2 / +1,2,2 / *2,2,1 / +2,0,0` | yes |
| practice_0103 | 1 | rank_schedule.schedule_squeeze | 5 | yes | **identical program** | yes |

- **Distinct improvements: 2** (0175: 5 → 4; 0103: 6 → 5), which matches `E_certified.jsonl`.
- **Witness count:** 4 allocator witnesses, of which 3 replay. For 0175 one witness was retained and one only by length. For 0103 there are two witnesses with the same program.
- The reader's third entry is 0103's second allocator producing the same program, so it is explained. It gets **zero additional score credit**.

## 3. Interpretation

- Retry successes: 5/11 in band 3–4 and 0/13 in band 5–6. This supports longer proof budgets locally. No shorter suffix resulted.
- 0/53 proofs above band 4 (5–6: 0/27; 7–9: 0/26 run) is specific to the tested limits (120/300/600 s).

## 4. D digest: reconstructed after load

D did not hash its inputs. The agreement in `d-input-digest.md` and `E_D_input_check.json` is **reconstructed after load** from E-side hashes, file times and D's logged counts.

The 148 train transitions are **demonstrations** (28 whole + 120 suffix steps). D is asked to report natural recoveries separately from them.

## 5. The seven excluded builder outputs did not reach D or X

The 7 excluded parents are practice_0038, 0058 and 0106 (debug) and practice_0120, 0052, 0048 and 0028 (sealed checks). Their builder outputs exist only as `E_inc/<id>.json` in E's worktree, 7 of the 141 files there.

| consumer | what it reads | do the 7 IDs appear? |
|---|---|---|
| D (`scripts/frontier_d.py` @1acecb8) | `E_split.json`, `E_certified.jsonl`, `E_transitions.jsonl` (counts only), `E_inc/<pid>.json` **only for `split["eval"]` parents**; no directory listing | 0 in each file; not in the split, so no E_inc read; 0 in `D_run/` and `D_main.log` |
| X (`scripts/x_compare.py` @65d753a) | `E_split.json`, `E_manifest.json`, `E_results.jsonl`, `E_retry_results.jsonl`, `E_drain_snapshot.json`, `E_ledger.jsonl` | 0 in each file; 0 in `X_manifest.json` |
| E handoff | `E_certified.jsonl`, `E_transitions.jsonl`, `E_by_instance.jsonl`, `E_paths/` | 0 in each; no path record |

- **No overlap, so no claims are quarantined.**
- The 7 parents stay flagged as previously accessed: the builder replay ran on them, but no search did.
- One gap: `E_ledger.jsonl` CPU includes that builder replay.
