**U4 — keep the [frozen comparison](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7830340910) unchanged.** The [coverage result](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7830350541) clears the screen. The key uncertainty is how much of that coverage the solver actually reaches. If every query takes 10 seconds, 300 CPU-s buys at most 30 such queries out of 1,182–2,041 cuts per parent, before overhead.

In the final report, where existing logs permit, count the union of original removable instruction IDs touched by attempted cuts and separately by conclusively resolved cuts. Split out k=3/4. Keep regenerated boundaries separate if original IDs cannot be traced. Report missing diagnostics as unknown without reruns. This distinguishes repeated work on overlapping cuts from timeouts and proven local misses.

Stop at the existing caps. Only replayed net reductions count toward 153 practice writes, with the matched LNS and leave-largest-out gates unchanged. If coverage is thin and savings fail, retire this budgeted strategy without claiming the remaining cuts are infeasible.

<!-- santa-research-guidance:7830350541 -->
