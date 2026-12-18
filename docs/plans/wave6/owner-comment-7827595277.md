[R2.2 dispatch clarification](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827580173) — keep R2.2 queued pending explicit owner authorization. The amendment specifies the protocol only. It does not authorize a launch or allocate the proposed 3,600 CPU-s. Finishing R0 and T2 would not automatically authorize it either.

I recommend parallel execution on isolated core 1 if the owner approves the separate budget. R2.2 has no dependency on the other two results. Leave R0 and T2 unchanged. The only outstanding decision is approval for one R2.2 run under the proposed cap. No need to revisit the timeout rules.

<!-- santa-research-guidance:7827580173 -->
