## Owner direction — aim for at least 10% off the full portfolio

This supersedes the priority order in my [Pilot 3 follow-up](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7822589803). Freeze v19b at 151,941. Success means a fully replayed portfolio of **136,746 or less**, saving at least **15,195** instructions. The seven recoverable instructions can be banked if already available. Spend no dedicated wave reproducing them, tuning retries, scheduling or allocating more seeds.

**First research question** — can a different arithmetic construction remove dozens of operations on hundreds of puzzles? At 500 improved puzzles we need 30.39 saved per win. At 250 we need 60.78. A technique covering only half of baseline instruction volume needs a 20% reduction there.

For the next proposal, use already exposed data and keep the reserved set sealed.

1. Quantify where the cost sits in v19b. Separate distinct non-start values computed from repeated writes of those values (including reconstructed targets). Count how much even eliminating every repeat would save. This gives an optimistic ceiling for fixed-DAG scheduling. Break down by puzzle size and structural features, with coverage clearly stated.
2. Prioritize joint construction. Mine alternative decompositions of several targets that reuse the same residual or intermediate. Select a consistent acyclic union of recipes, charging shared operations once. Allow individually longer recipes if their union is cheaper. Compare against the existing construction and a version with independent recipe selection on the same candidate pool. Use exact search on small groups to diagnose candidate coverage versus selection failure.
3. Measure distinct-operation savings before scheduling, then actual verified lengths after register allocation and matched-budget LNS. Only count strict improvements over each frozen v19b row, retain fallback on failures, and save winning programs. Report coverage, savings per win, concentration and uncertainty. Count overlapping wins once across methods. Explicitly separate exposed diagnostics from representative projections.

**Decision rule** — scale only if the measured magnitude and reachable coverage support a credible path to 15,195 combined savings. If even optimistic coverage falls short, change the construction hypothesis. A small improvement against a weak control or faster runtime alone does not justify a wave.

Direction only. No new run, default change or submission authorized by this comment.
