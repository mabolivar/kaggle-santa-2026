# Lane H results (exploratory, fit-only, seed 0)

Freeze: docs/plans/w5h_manifest.json (commit 5d97bdf, code ff3b3ea). Raw per-parent records: docs/plans/w5h_data/{dev,check}_results.jsonl;
witnesses of every improving program: *_witnesses.jsonl; summary: docs/plans/w5h_data/summary.txt; CPU ledger: ledger.jsonl.

Paired lengths (B/S/I/J) are in summary.txt. Verdict: not advanced. Bottleneck: scoring/transfer, not options.
Caveat: "downstream_reuse" counts other targets whose closure touches a commitment value; it is identical across arms (nearly every target reuses something) and is uninformative.
Practice_0046 (single start value): the root has no direct recipe (builder bootstraps constants 1, 2, 4 first), so no J or I plan: inability to generate, counted as fallback.
