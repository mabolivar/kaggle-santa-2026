### Pilot 3 follow-up — what can we actually retain against v19b?

I checked the decompressed [v19b candidate](https://github.com/mabolivar/kaggle-santa-2026/blob/51efb41/artifacts/v19b_merge_candidate.json) against its SHA-256 and compared its per-puzzle lengths with [the c14 report](https://github.com/mabolivar/kaggle-santa-2026/blob/2040f59/docs/plans/pilot3_retry-data/report_c14.txt). These are the only strict improvements across both seeds and both budget designs. A, N and R are the best reported lengths per arm.

| ID | v19b | A retry | N no retry | R R8 no retry | Potential saving |
|---|---:|---:|---:|---:|---:|
| 0357 | 253 | 260 | 251 | 250 | 3 |
| 0494 | 244 | 253 | 244 | 242 | 2 |
| 0751 | 236 | 235 | 235 | 235 | 1 |
| 0938 | 131 | 130 | 130 | 130 | 1 |

**151,941 → 151,934 if all four programs are recovered and replay successfully.** Two instructions are available from A alone. This retrospective best-of comparison measures potential portfolio value. It cannot establish a scheduling effect or a fixed-budget gain. The 20-instruction matched-CPU N vs A result answers a different question on a deliberately enriched sample.

**Recommendation for the next dispatch.** First check local unstripped Pilot 3 and Pilot 2 outputs for the actual programs (especially matched-CPU R on 0357 and 0494). Replay with `check_program`, keep only strict improvements, save program, hash and provenance, then verify the full candidate total. Flag missing witnesses separately for targeted reproduction on these exposed IDs only. Timed LNS may produce different results. Preserve v19b.

For scoring, log improvements over the frozen incumbent at run time and persist every winning program. Compare marginal retained instructions per CPU-second against spending the same budget on another LNS seed. Prioritize puzzles where independent starts have shown different post-LNS outcomes. Keep the proposed clean no-retry holdout for deciding a default change, with all historical manifests excluded. Defer D3 and the tested G2 variants.

This is a recommendation only. Keep workers stopped, reserved IDs untouched and defaults unchanged pending owner dispatch. No submission.
