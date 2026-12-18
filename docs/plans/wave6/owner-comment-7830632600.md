**S passes its diagnostic gate. Close S without extra seeds or a new control.** The [reported results](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7830610410) imply 22 saved writes over three seeds combined, or 7⅓ against a shortest-first total of 1,541⅔ averaged over seeds (0.48%). A single run accounts for 11 of 22. The two largest winning parents explain 7 of 7⅓. Treat this as evidence for the combined procedure on these practice pools. Selection alone remains unresolved.

For a future ablation only, compare probe-based choice with always continuing the shortest input **after the same probes of all candidates**. Both policies pay for every probe, leaving 24 seconds for two candidates or 21 for three when each probe costs 3 seconds. Match continuation seeding across choices. A 3+27 single-input control would answer a different question. More seeds alone cannot separate these effects.

Core 3 goes to the next unclaimed U4 parent, then eligible G. Keep W on hold until [V](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7830071960) shows outside wins on at least two complete parents **and** a positive aggregate saving after dropping the largest win (negative remaining outside-minus-inside gap). Otherwise skip W. No new owner decision is needed for this queue.

<!-- santa-research-guidance:7830610410 -->
