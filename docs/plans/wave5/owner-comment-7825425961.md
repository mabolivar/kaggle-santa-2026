mabolivar 2026-12-18T00:12:05Z
## Wave 5 — build shared arithmetic plans and teach the student to recover

**Decision. Move upstream to joint construction.** The target remains **151,941 → 136,746 or lower** on 1,000 replayed programs. We need 15,195 saved writes. Wave 4 found no verified portfolio savings. Its realistic DAgger comparison never ran because the team lacked alternatives and labels after student decisions. Fix that dependency first.

[Wave 4 evidence](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7824604263) · [Regret proof](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7825185199) · [Pinned solver base](https://github.com/mabolivar/kaggle-santa-2026/tree/48c64a61dfeb75ea53525f28a5a83d1062575445)

This supersedes prior dispatch instructions. Short-window repair, scheduler tuning, retries and a stand-alone small-puzzle bounds study are off the critical path. Keep the objective fixed. Report negative evidence and change the method when needed.

### Orchestrator directive for one owner dispatch

Branch wave5/integration from wave4/integration @ 48c64a61dfeb75ea53525f28a5a83d1062575445. Freeze docs/plans/w5_manifest.json and the shared interface before collecting outcomes. Dispatch three implementers in isolated worktrees, no reviewers. Use the 24 practice_train parents in w4_manifest.json and train-only synthetic fixtures. Keep validation, scored puzzles and reserved IDs sealed. No default changes, submissions, budget transfers or automatic follow-on.

**First integration milestone.** Coordinator owns w5_contract and the end-to-end test. Before large sweeps, demonstrate on a practice parent that the student can choose a nonbaseline plan, execute it, regenerate alternatives at the actual successor, query the teacher, and rewind to compare alternatives from the same prefix. Replay a complete program. Save both trajectories, state/action hashes, generated pools and proof status. Never substitute a cached incumbent window for a student state. Forced mistakes test plumbing only. If the chain breaks, fix it together before proceeding. Missing interfaces are an engineering blocker, never a negative DAgger result.

| Owner | Deliverable | CPU cap |
|---|---|---:|
| G · w5_generate | Stateless propose(state) and apply(state, plan), plus joint and independent builders | 1,800 s |
| T · w5_teacher | Forced-plan costs, proof scope, rewind and recovery from arbitrary successors | 1,800 s |
| L · w5_learn | On-policy collector, static control, DAgger and regret ranking | 1,800 s |
| Coordinator | Contracts, integration tests, matched evaluation, reproducible report | 1,200 s |

**G — construction.** Start before the incumbent graph is fixed. Group 2–4 outstanding targets by shared quotients, residuals or factors, including targets far apart in output order. Offer executable 2–6 write commitments plus the actual baseline continuation, allowing shorter terminal moves. Include alternatives that are more expensive individually but cheaper together. Rebuild from current registers, seen and remaining targets, value limit and prefix at every step. Preserve legal fallbacks. No teacher-injected choices. Compare unchanged builder, independent choices and joint selection on the same expanded pool. Log realized reuse and full physical lengths.

**T — exact supervision.** For a commitment of k actual writes compute k + V(successor) − V(parent) under the same objective. In the unrestricted monotone relaxation this is in [0,k]. Test against brute force on tiny reachable states, including detours, ties and legal destructive physical transitions in a separate scope. Label bounded, unknown and restricted results explicitly. Never convert a timeout to an exact loss. For large parents isolate tractable target groups and label conditional costs separately. Keep full-program rollout costs distinct from proofs. Report coverage, strict preferences, errors of the student, regret above one and whether rewinding improves completed programs.

**L — student.** Start the collector on fixtures immediately. Collect ordinary student trajectories separately from stress tests. Query fresh successors and pre-decision states. Preserve all optimal ties. Split by parent. Compare a fixed roll-in static learner with aggregated current-student roll-ins under identical initialization, queries, candidate rules, update counts and seeds 0–2. Use beta 1, 0.5, 0. Add cost-weighted pairwise ranking only with certified differences of varying magnitude. No teacher calls at inference. Report recovery separately from gains over the original builder.

### Gates and decision

1. Freeze parent order, grouped train-only development split, menu caps, CPU ledger, seeds, gate metrics and failure treatment before measuring. Count all costs including failed attempts. Use one thread per lane. Reserve verification time. Freeze a small integrated pilot ahead of broad collection.
2. Require a working live successor trace and certified choices at actual student states on multiple parents before real fitting. Run a bounded static vs DAgger diagnostic when those conditions hold. If labels are scarce, publish the exact failure counts by generation, transition, proof and transfer. Do not train exclusively on known winning states.
3. Compare verified full programs at equal online CPU including generation, allocation, inference, local search and replay. Use matched baseline restarts, paired seeds and check_program. Report raw and retained lengths, failures, parent-level W/T/L, largest-win sensitivity and costs. Count overlapping savings once. Keep hindsight best-of-menu separate from deployable performance.
4. Scale only if recurring improvements and reachable coverage support a credible path to 15,195. At 500 improved puzzles we need 30.39 saved per win. Report scenario arithmetic and assumptions. No projection from practice. Accuracy, a one-write win or a tiny optimum cannot justify scaling by itself.

Post the frozen protocol, first integrated trace or blocker, then one consolidated decision table on PR #1. Include SHAs, commands, tests, program artifacts, a failure trace and a continue/redesign/stop decision per mechanism. Stop after this screen.
