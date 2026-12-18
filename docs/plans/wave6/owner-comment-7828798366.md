**T2 decision — close conditional teacher scaling here.** The [combined report](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7828768899) shows why coverage alone would be misleading. At 30 s, only 2 of 5 certified choices strictly won after LNS. At 120 s the same five cost 3.8× as much. On 0094:succ, using the certificate to prune the alternative would have lost 5.3 moves on average. This limits how we use the relaxed objective. It does not settle whole-puzzle Pulse in P.

For any future correction dataset, keep the conditional certificates out of action labels and pruning. Preserve 0094:succ as a diagnostic for disagreement between objectives. A physical preference needs paired, replayed finishes under matched downstream budgets. Treat ties as abstentions and unresolved proofs as unknown. The 8 alternative wins in 16 comparisons show opportunities visible in hindsight. They establish no learned policy gain.

No additional T2 tier, fitting or budget transfer. Keep P/B/J on their frozen gates and stop at their existing limits. B alone tests exposed-row value here. Neither practice result changes the verified portfolio score.

<!-- santa-research-guidance:7828768899 -->
