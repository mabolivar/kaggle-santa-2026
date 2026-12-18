# Night lane P: whole-puzzle exact Pulse scaling, results

Dispatch: santa-pr1-night-P-v1 (owner comments 7828480577 §P and 7827850170). Branch night/pulse-whole from 375e23b.
Freeze commit: 34198d0b1795c5c15c4cd084c729a62349c690a0 (docs/plans/night/P_manifest.json). It was frozen before any search on the nine.
The searches ran on 2026-12-18 from 03:00 to 04:31 UTC, pinned to core 2, single-threaded, one process per puzzle.

These are practice-screen results only. They make no score, exposed-subset or portfolio claim.

## Setup (frozen)

- **Incumbents.** The nine verified builder incumbents were reproduced with the unchanged builder (split_beam.construct K=128, then rank_schedule.schedule_squeeze, then check_program). All full program_sha values match w5_manifest. Total U = 1,655 and total n = 270.
- **Search.** helper_pulse's exact relaxed oracle, with its unrestricted iterative-deepening loop replicated to log each depth. Tests show it is identical to decide().
- **kmax.** U − n − 1 on every row (all nine are nontrivial, gaps 64 to 224).
- **Limits and checkpoints.** One continuous search per puzzle, with process-CPU checkpoints at 5/30/120/600 s, a 5 GiB RSS guard and no node limit.

## Final table (sorted by initial gap U − n)

"exh@t" is the deepest fully excluded helper budget at that CPU checkpoint, and L = n + exh + 1.

| id | U | n | U−n | kmax | n+13 ceiling | exh@5 | exh@30 | exh@120 | exh@600/final | L final | U final | gap | stop | nodes | peak RSS MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0007 | 93 | 29 | 64 | 63 | 42 | 4 | 5 | 5 | 5 | 35 | 93 | 58 | cpu_timeout | 174572 | 146.7 |
| 0094 | 129 | 28 | 101 | 100 | 41 | 4 | 4 | 5 | 5 | 34 | 129 | 95 | cpu_timeout | 182787 | 156.9 |
| 0059 | 135 | 32 | 103 | 102 | 45 | 4 | 5 | 5 | 6 | 39 | 135 | 96 | cpu_timeout | 199092 | 138.9 |
| 0111 | 167 | 29 | 138 | 137 | 42 | 4 | 4 | 5 | 5 | 35 | 167 | 132 | cpu_timeout | 153353 | 134.2 |
| 0075 | 184 | 32 | 152 | 151 | 45 | 4 | 5 | 5 | 6 | 39 | 184 | 145 | cpu_timeout | 200007 | 133.7 |
| 0158 | 221 | 32 | 189 | 188 | 45 | 4 | 5 | 5 | 6 | 39 | 221 | 182 | cpu_timeout | 193131 | 130.2 |
| 0012 | 234 | 29 | 205 | 204 | 42 | 4 | 5 | 5 | 6 | 36 | 234 | 198 | cpu_timeout | 217736 | 146.4 |
| 0060 | 238 | 29 | 209 | 208 | 42 | 4 | 4 | 5 | 5 | 35 | 238 | 203 | cpu_timeout | 169621 | 141.5 |
| 0046 | 254 | 30 | 224 | 223 | 43 | 6 | 6 | 7 | 7 | 38 | 254 | 216 | cpu_timeout | 290268 | 164.7 |

Per-depth completion (budget: CPU s / nodes), one continuous search per puzzle:

- 0075: b3: 0.019s/19, b4: 0.463s/310, b5: 13.772s/6258, b6: 461.942s/154792
- 0158: b3: 0.02s/19, b4: 0.478s/304, b5: 13.37s/6073, b6: 458.395s/150208
- 0111: b3: 0.072s/36, b4: 2.778s/1038, b5: 115.532s/32806
- 0094: b3: 0.029s/24, b4: 0.889s/490, b5: 30.634s/11906
- 0046: b3: 0.001s/6, b4: 0.01s/26, b5: 0.117s/181, b6: 2.053s/1987, b7: 47.106s/30748
- 0059: b3: 0.017s/18, b4: 0.4s/281, b5: 11.327s/5438, b6: 381.684s/129902
- 0007: b3: 0.026s/23, b4: 0.719s/420, b5: 23.504s/9238
- 0060: b3: 0.041s/29, b4: 1.436s/691, b5: 55.145s/18692
- 0012: b3: 0.017s/19, b4: 0.417s/311, b5: 12.44s/6251, b6: 415.523s/153893

SUMS: L 330, U 1655, n 270, score gain 0, proved 0
PUZZLES WITH NEW EVENT AFTER 120 s: ['0075', '0158', '0059', '0012']
LEDGER TOTAL CPU-s: 5506.6

## Outcome

| | value |
|---|---|
| Puzzles run / planned | 9 / 9 (full coverage) |
| Stop causes | cpu_timeout 9; exhausted 0; memory 0; relaxed optimum 0; process failures 0 |
| Proofs (L = U) | 0 |
| Relaxed witnesses / replayed physical witnesses | 0 / 0 (no witness arose, so no P_witnesses/ directory was created) |
| Score gain (replayed U reduction) | **0** (U stays 1,655) |
| Sum of certified L over n | 5 s: 317, 120 s: 326, 600 s: 330 (n = 270) |
| Lower-bound gain, 120→600 s | +4: one extra depth (b6) on 0075, 0158, 0059 and 0012 |
| Lower-bound gain, 5→600 s | +13 |
| Peak RSS | 130–165 MB per process; memory was not a constraint |

### Gains by initial gap U − n

| gap group | puzzles | L gain 120→600 | score gain | remaining gap (sum) |
|---|---|---|---|---|
| 64–103 | 0007, 0094, 0059 | +1 (0059) | 0 | 249 |
| 138–189 | 0111, 0075, 0158 | +2 (0075, 0158) | 0 | 459 |
| 205–224 | 0012, 0060, 0046 | +1 (0012) | 0 | 617 |

**Counterfactual.** The 12-helper ceiling n + 13 is 41 to 45, against U of 93 to 254. That ceiling would never let the old kmax=12 driver certify any of these incumbents. It is computed here, not run. The deepest budget excluded in this run was 7, so the cap was never binding in practice either.

## Decision (frozen rule)

Between 120 s and 600 s, four puzzles completed one more helper depth: 0075, 0158, 0059 and 0012. No puzzle produced a proof or an improved witness. The termination condition ("nothing new on any puzzle") is therefore **not met**. Under the "only L improves" clause the result is classified as **proof research only, with no score value**.

- **Score track: negative.** Zero replayed reductions on nine puzzles at 600 s each, so this engine gives no progress toward 136,746 at this scale.
- **Proof track: kept, but the scaling is poor.** Measured per-depth CPU ratios (b4→b5, b5→b6) range from about 23× to 42×:
  - on eight puzzles, b4 takes 0.4–2.8 s, b5 11–116 s, and b6 382–462 s on the four that finished it;
  - 0046, which has a single start value, is the outlier: b6 in 2.1 s and b7 in 47 s, with ratios 10–23×;
  - at those ratios, b7 would need several CPU-hours per puzzle on the other eight;
  - the remaining gaps are 58–216 helpers.

  More CPU cannot close these gaps, which matches the plan's fallback: "revisit bounds".

## Next bottleneck

Iterative deepening on the helper count has exponential cost per depth: each depth adds about +1 to L for 30× the CPU. Meanwhile the incumbents sit 60–220 helpers above n. The bottleneck is the strength of the lower bound, not runtime or memory (under 170 MB). A useful continuation needs a structurally stronger relaxed bound, for example a bound function in _Search.bound, or LP and covering bounds over target groups. Pure runtime scaling is not it.

## CPU and artifacts

- **Ledger:** docs/plans/night/P_ledger.jsonl, total about 5,522 CPU-s of the 7,200 budget. This includes a 15 s conservative estimate for helper commands that ran outside the pinned wrapper (n/gap computation, manifest generator, interim report renders). Those commands were not pinned to core 2.
  - 9 × 600.1 s searches;
  - 78.9 s incumbent reproduction;
  - 6.6 s tests;
  - 20.2 s debug smoke on 0038;
  - reporting.
- **No reruns and no replacements.**
- **Ledger correction.** Line 1 says started_utc 03:05Z, which is wrong: work began at 02:52 UTC and the runner launched at 03:00:33 UTC. A correction line was appended rather than rewriting line 1.
- **Source hashes.** After the run, all 22 manifest source_sha256 entries were re-verified and all match.
- **Report script.** scripts/pulse_scale_report.py was written after the first outcome (0075) and is not in the frozen hash list. It only tabulates rows.
- **Files:**
  - docs/plans/night/P_manifest.json (frozen protocol)
  - docs/plans/night/P_incumbents.json
  - docs/plans/night/P_rows.jsonl (4 checkpoint rows plus 1 final row per puzzle, with per-depth CPU/nodes/RSS)
  - docs/plans/night/P_runs/ (per-puzzle outputs and start markers)
  - docs/plans/night/P_run.log (force-added; *.log is gitignored)
  - scripts/pulse_scale.py
  - scripts/pulse_scale_report.py
  - tests/test_pulse_scale.py
- **Failure counts:** process 0, incumbent sha mismatch 0, schedule/replay 0 (no witness arose), memory 0.
