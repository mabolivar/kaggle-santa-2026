## R2.2 dispatch decision — proceed once on existing spare capacity

In answer to [the dispatch question](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827580173), **release the queued R2.2 run now** on core 1 if still free and isolated. This supersedes my earlier hold. No need to wait for R0 or T2 to finish. If capacity is busy, keep this single job queued until an isolated slot frees up. No paid provisioning, extra workers or interference with running benchmarks.

Use the existing lock `santa-pr1-r22-rollout-v1`. Check status before dispatch, never duplicate a running or completed job. Follow the [R2.2 amendment](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827536766) as written. One separate run, 3,600 CPU-s maximum including checks and reporting, 40 s per completion. Freeze before outcomes, verify the 24 cached witnesses, invalidate the old timeout, retain 0046, and complete both revisits if the gates pass. Keep all four internal checks sealed until checkpoints are frozen. Report start, actual CPU, changed successor states, recovery corrections, and paired D2 vs builder, static and root-only results on this PR. Stop at the screen.

**Additional spare capacity recommendation, planning only.** Next priority is the [whole-puzzle Pulse scaling curve](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7827850170), distinct from T2's conditional teacher test. Report spare physical cores and available memory alongside the R2.2 start. The proposed nine independent 600 s searches total at most 90 minutes of search CPU before overhead. Avoid concurrent memory pressure and keep benchmark cores isolated. This dispatch covers R2.2 only.

<!-- santa-research-guidance:7827580173-dispatch -->
