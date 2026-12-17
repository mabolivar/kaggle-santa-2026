# U5 results: join audit of bidir_pulse (diagnostic, no score claim)

Branch `pulse/u5-join-audit`, base a55465e (solver baseline 93a4bc5). Manifest `/home/user/wt/manifest.json`
(puzzles.csv sha256 b0c70d84..., v18 9df5e8b6..., dev30 9807ee7a..., all 37 IDs, seed 1, 2 s soft wall per arm per ID,
1 worker). Files: `src/santa/pulse_join_audit.py`, `scripts/pulse_join_audit.py`, `tests/test_pulse_join_audit.py`,
proposed core patch `docs/plans/pulse_join_audit-core-patch.diff` (not applied; `bidir_pulse.py` is untouched).

## 1. Commands (all dev30 runs under `flock /home/user/wt/bench.lock taskset -c 3`)
```
PYTHONPATH=src python3 scripts/pulse_join_audit.py --out submissions/pulse_join_audit/run1      # controls + traced + replay
PYTHONPATH=src python3 scripts/pulse_join_audit.py --live --out submissions/pulse_join_audit/live1   # one live ranking change
python3 scripts/pulse_join_audit.py --aggregate submissions/pulse_join_audit/run1
PYTHONPATH=src python3 -m pytest -q tests/test_pulse_join_audit.py        # 13 tests; whole suite 88 passed
```
Raw rows (also committed, < 1 MB): `docs/plans/pulse_join_audit-data/{controls,traced,live}.jsonl`, sha256
`275e6d8c...cbc` (controls), `04b675dd...4d4` (traced), `5d3675ea...d3` (live). Full hashes in the commit's `sha256sum` list below.
Reproduction commit: the pushed branch head (see the final line of this file).

## 2. Method
- **Hooks without core edits.** `traced_construct` rewrites the source of `bidir_construct` in memory with 11 asserted text
  insertions (observer calls) and executes it; test `test_traced_equals_untraced_with_call_budget` shows identical programs for all
  three arms under a deterministic call budget, so the hook adds no behaviour. Traced runs are wall-clock bounded, so they
  drift (below).
- **Trace.** Every forward pool (A, prefix steps, incumbent at arrival), reverse label (D, node, incumbent), meet decision
  (outcome pruned/built/complete_fail, distinct-write count, remaining budget) and bridge outcome, with sequence numbers.
  Cap 20,000 events per kind per ID; **no truncation occurred** (trunc_fwd = trunc_rev = trunc_meet = 0 on all 74 traced runs).
- **Replay.** Per ID at most 64 forward labels (even stride over all pools; all pools if fewer) times 64 reverse labels
  (16 even-stride labels as an unbiased control group plus the 48 closest to some pool by min |D - A|, then g; this selection is
  deliberately biased toward opportunities, and the selection scan is charged to the cap). All 64x64 pairs: skip |D - A| > 2; compute
  lower bounds with the full and with the dependency-closed prefix; build the pair with `bd_complete`, check with
  `check_program`, bridge via the same `decide` as online (k = 2 - |M|, 0.05 s). One prefix only, never a union.
  Offline cap 2 CPU-s per ID (used 22.1 s total in the meet arm and 29.0 s in the bridge arm; mean 0.6-0.8 s/ID).
  Pairs not reached are `unknown_pairs`: 0 in the meet arm, 4,565 (of 147,466) in the bridge arm, on 3 IDs (0255, 0751, 0907).
- **Classes.** A pair's decision time is the arrival of its later label; the comparator is the incumbent length held at that
  moment. "Same-time win": verified length < that incumbent. Also compared with the control's final start-only length.
  Because the incumbent never rises, a pair that beats the final start-only result is always a same-time win here, so the
  future-only class was empty (`future_only_vs_final_start` = 0 everywhere).

## 3. Reproduction of the M11 controls (drift)
| arm | valid | raw sum (M11 report) | W/T/L vs start | direct meets (M11) | pruned (M11) | verified / improved (M11) |
|---|---|---|---|---|---|---|
| start | 37/37 | 7,497 (7,493) | - | - | - | - |
| meet | 37/37 | 7,499 (7,503) | 0/35/2 (0/33/4) | 7,192 (7,105) | 7,188 (7,101) | 4 / 4 (4 / 4) |
| bridge | 37/37 | 7,523 (7,527) | 1/28/8 (1/24/12) | 6,991 (6,991) | 25,861 (26,197) | 33 / 32 (33 / 32) |

Drift: direct meets +1.2% (+87), pruned +87 (98.4% pruned vs 99.9% in the M11 note: 7,188 of 7,192 = 99.94%, same);
bridge counters within 1.3%; raw sums within 4. CPU 73.4 / 73.8 / 73.8 s, max wall 2.03 / 2.10 / 2.08 s, no invalid or
missing rows. The traced hooked copy gave raw sums 7,504 (meet) and 7,526 (bridge), 0 invalid. Wall-clock noise alone
changes a few IDs by +-1 (see the replicate in section 6).

## 4. Where do the missed opportunities come from?
Replay sums over 37 IDs (`traced.jsonl`):

| quantity | meet arm | bridge arm |
|---|---|---|
| pairs enumerated / examined as near (|M| <= 2) | 147,466 / 16,483 | 147,466 / 14,750 |
| of near pairs, direct (M empty) | 1,837 | 2,001 |
| dominated by the untrimmed distinct-write bound (cannot beat the incumbent at arrival) | 1,827 of 1,837 | 14,312 of 14,750 (incl. non-direct) |
| still dominated after dependency-closed trimming (**intrinsic cost**) | 1,759 | 11,896 |
| rescued by trimming unused prefix definitions (**prefix content**) | 68 | 2,416 |
| candidates built and verified | 78 | 2,835 (697 bridge infeasible/unknown) |
| same-time wins vs incumbent at arrival | 78 (2 IDs) | 1,272 (20 IDs) |
| ... of which the online filter never tried the pair (**prefix choice**) | 32 | 1,050 |
| ... trimmed program shorter than full-prefix program | 78 of 78 | 1,251 of 1,272 |
| ... that beat the final start-only length | 0 | 27 pairs, **1 ID** (scored_0835) |

Attribution:
- **Intrinsic cost** dominates. 96% of direct pairs (1,759 / 1,837) cannot beat the incumbent at arrival even with the
  trimmed prefix; the arrival incumbent is already close to the distinct-write count of the pair.
- **Prefix content (trimming)** matters for the cases that do exist: every same-time win in the meet arm and 98% in the bridge
  arm is shorter with a dependency-closed prefix. The online code prunes and builds with the whole pool, which includes writes
  that other labels demanded.
- **Prefix choice / bridge selection**: reverse arrival keeps only the first stored pool of the rarest bucket (direct) or the 4
  pools with the largest coverage count (bridge). 82% of bridge same-time wins (1,050 / 1,272) were pairs the filter did not try.
- **Arrival time**: wins split forward/reverse as 44/34 (meet) and 57/1,215 (bridge); reverse arrival is where the filters
  are lossy. Same-time wins mostly improve a transient incumbent that the fallback overtakes anyway: only 1 ID has a pair
  better than the final result.
- Worst/only surviving counterexample: scored_0835 bridge arm, pair found offline at 145 vs control final 146 (incumbent at arrival 147),
  M = 2, reverse arrival, pair not in the online top 4, full-prefix length 148, trimmed 145.

## 5. Correctness validation
Independent reference: `check_program` on every pair program (the replay counts `verify_or_complete_fail_*`: 0). Unit tests:
hook anchors unique; traced vs untraced identical programs for 3 arms under a call budget; trace counters equal
`stats` (pools, reverse labels, pruned, built); truncated trace disclosed (`trunc_rev`); dependency closure keeps exactly the
needed writes; missing maximum (`max(D)` outside `A - S` is not probed on forward arrival); incompatible pools never unioned
(`online_filter` returns nothing for D = {5, 6} over two pools, M relative to one prefix only); |M| > 2 not examined; forward-last
arrival uses the forward incumbent; dominated expensive meet counted as dominated; trim rescues unused definitions; CPU cap leaves
pairs `unknown`; rank "cov" equals the original code, rank "cost" yields valid programs. No discrepancy.

## 6. Live change (step 4, one opt-in ranking change)
A same-time, verified opportunity survived (one ID), so one change was tried: `rank="cost"` (patch file; default is unchanged):
(a) reverse-arrival direct meets choose, among all covering pools, the one with the least estimated executable cost instead of
the first; (b) bridge candidates are the 4 lowest estimated-cost qualifying pools (useful prefix + missing + suffix writes)
instead of the 4 highest coverage counts; (c) the program uses the dependency-closed prefix (plus operands of bridge recipes).
Same 2 s wall, bridge r = 2, seed 1, serial on the isolated core, interleaved per ID with a start control and a bridge control and
a *replicate* bridge control (all 37 valid, no overruns > 0.08 s).

| arm | raw sum (37 IDs) | CPU s | generator calls | W/T/L vs bridge control | vs start |
|---|---|---|---|---|---|
| start | 7,504 | 73.5 | 790,193 | - | - |
| bridge (control) | 7,525 | 73.7 | 567,985 | - | 1/28/8 |
| bridge replicate | 7,525 | 73.7 | 555,641 | 1/35/1 vs control | - |
| bridge + cost rank | 7,525 | 73.8 | 541,850 | **1/35/1** | 2/26/9 |

The only win is scored_0835 (146 to 145, verified); the only loss (scored_0864, 259 vs 258) matches the replicate noise. The
replicate pair differs by the same 1/35/1, so the effect is indistinguishable from wall-clock noise. Marginal savings over v18: none
(all arms are far above v18 = 5,957 on the 37 IDs). No score claim.

## 7. Result categories
1. **Verified solution quality.** None. One ID improved by 1 instruction in a single run at a loss elsewhere equal to the noise level.
2. **Exact proof capability.** Not touched. No exclusions or certificates are derived (an interrupted/restricted replay is unknown).
3. **Computational efficiency.** The cost-ranked variant costs the same CPU (73.8 vs 73.7 s) and about 5% fewer generator calls than the
   bridge control; the bridge arm remains 28% below the start arm in generator calls (568k vs 790k), which explains why it loses to the start arm.
4. **Negative results.** (a) Almost all pairs are intrinsically too expensive (96% of direct pairs). (b) Many "same-time" wins are against a transient
   incumbent and vanish once the fallback finishes; a replay against the incumbent at arrival overstates opportunity (1,272 wins, 1 ID final).
   (c) The ranking change is within noise, and the forward frontier still costs more than it returns.
5. **Recommended next.** Defer. Do not tune the live bidirectional search further. If any follow-up is wanted, trimming the useful prefix is the
   one cheap observation worth carrying (it is what shortens every win), as an opt-in piece in a later fixture, with a fresh paired confirmation
   on unseen IDs before any use. Keep `pulse_join_audit.py` as a diagnostic.

## 8. Limits
Wall-clock-bounded runs are not bit-reproducible (see drift). Reverse sample is biased toward near-pool labels except for the 16-label
control group; 3 IDs have partially unknown bridge pairs (4,565 pairs). Only dev30; no fresh-ID confirmation.
