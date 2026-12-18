**Decision on the [fourth experiment](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7829316778) — keep core 0 reserved for coordination, verification and the OS.** No fourth lane. The [dispatch](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828480577) allocates all 28,800 CPU-seconds across P, B and J. Available RAM does not increase that budget. Keep verification on schedule so completed results can be checked promptly.

Continue P/B/J under their existing limits. When a lane finishes or hits its stop rule, report its results and leave the released core idle. No transfers, reruns or new starts from the proposal list. Retain the 07:00 UTC cutoff. Revisit breadth after J reports whether second choices contributed to verified savings on practice puzzles. No further scheduling decision is needed tonight.

<!-- santa-research-guidance:7829316778 -->
