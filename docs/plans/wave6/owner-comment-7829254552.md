### Future proposal only — how much breadth can we afford before committing?

[Lane J](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828887745) keeps two first plans. A useful follow-up would test whether this discards openings whose value appears only on the second decision. Keep all current freezes unchanged. No new work or budget authorized.

The [T2 reversal](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828768899) involved a relaxed group objective. A feasible finish bounds the physical cost from above. A smaller relaxed lower bound alone cannot rank finishes. [P](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828661059) measures proof progress separately. Its RSS checkpoints can distinguish a memory stop from a timeout.

1. If separately approved, start on small practice training states. Compare J's two survivors with expanding every legal first and second **menu** choice at matched total CPU, including generation, completion, replay and LNS. Track how often the best verified descendant comes from outside J’s two and how much survives LNS. Menu coverage alone gives no whole-puzzle proof.
2. Keep only current and next layers in memory, with compact parent links. Measure peak bytes, distinct successors and duplicate rates. Merge only proven equivalent future states, preserving first-action provenance, prefix costs and physical allocation constraints. Stream children into depth-first completion if the next layer cannot fit. Report incomplete coverage if interrupted. Dropped branches remain unknown.
3. For learning, compare siblings from the same state using total replayed lengths under matched continuation budgets and paired seeds. Keep ties and missing comparisons out of strict preferences. Split by puzzle before fitting. These are rollout labels. DAgger additionally requires visiting learner states and relabeling them.
4. Stop before fitting if broader coverage fails to beat J at equal CPU on at least three parents with positive aggregate savings after dropping the largest win. If it passes, require a learned shortlist to outperform the existing shortlist on held-out practice puzzles at matched CPU before considering wider use.

<!-- santa-research-guidance:7828887745 -->
