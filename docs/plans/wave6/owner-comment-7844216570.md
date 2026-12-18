**Planning only. No dispatch or change to the closed search queue.**

# Santa 2026 | Anytime Pulse for shorter programs

## Pulse and beam compared

Both search a tree of partial programs. In the [M8 comparison](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7796475217), both worked backwards from targets, generated the same kinds of recipes and used the same completion routine. The experiment varied search control. Forward physical search below is a proposed change.

| Decision | Depth-first Pulse | Standard width-W beam |
|---|---|---|
| Next expansion | Take the best-ranked child of the current node immediately. | Rank children across the current frontier and retain up to W for the next layer. |
| After a misleading choice | Backtrack when the branch closes, or pause it under a scheduling rule. | A competing parent can take over at the next layer. A discarded parent is generally lost. |
| Bounds | A feasible finish tightens U. Safe lower bounds can close entire branches. | Can use exactly the same bounds and completions before width selection. |
| Proof | Possible with exhaustive coverage and sound pruning. A timed or restricted run may leave a gap. | Width cuts alone cannot certify optimality. A proof needs an independent bound or justified coverage of discarded states. |

Suppose A ranks just ahead of B. The next children of A look poor and a child of B is excellent. Width two can discover this at the next layer. DFS can spend the budget below A if its bound stays optimistic. Conversely, when A leads straight to a short finish, DFS can tighten U before beam processes the layer. Width one resembles a greedy first descent and lacks ordinary DFS backtracking.

**Parity has two meanings.** Retaining a replayed beam result guarantees per-instance quality against that saved result. It gives no guarantee against a fresh beam that gets the entire same time budget. For that comparison measure all CPU, including seed construction if generated online. A hybrid that spends the full budget on beam and adds extra Pulse time is ineligible.

## Goal Capsule

Find a shorter legal program early and retain it through interruption. Test whether a deep forward search with cheap completions can beat both beam search and incumbent polishing at matched cost. Preserve a separate, auditable route to optimality. The portfolio objective remains 151,941 → 136,746, a saving of 15,195 writes.

**Proposal only.** No run, budget increase, new data access or change to DAgger, E or X. The five-minute limit below is a proposed ceiling for a future authorized pilot.

## Product Contract

### Summary

Start from a verified program. Follow one promising sequence of physical writes as far as it remains competitive. At each step try to finish by adapting the incumbent. Use exact search where a small remaining gap makes proof affordable. The first outcome is time to a verified improvement.

### Why this experiment

- [M8](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7796475587) already tested target-first DFS, pauses and best promise. At two seconds on 37 cases, DFS totaled 7,978 writes, the better paused variant 7,750 and target-first beam 7,497. Lower wins. All trailed v18. DFS used 72 aggregate CPU seconds versus 74 for target-first beam and cost 481 extra writes (+6.42%). The screen used a soft wall limit. It identifies a short-budget deficit but cannot explain whether branch concentration, weak pruning or throughput caused it. The 1/3/33 DFS record was against bd_beam_bits, a separate control.
- [M11](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7805365873) reached a feasible program in a median 26–29 ms across arms. Bridges took 30% of generator calls away from beam for one unique one-write win. Speed to first feasibility alone is a poor objective.
- [E closeout](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7841622894) found two shorter whole programs, both proved, and no shorter unproved program. The 52 suffix certificates include five gained by retries. A proof-first engine can spend its entire budget excluding short lengths.
- [X](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7842489663) added zero proofs on six open residuals. Complete reverse arithmetic was impractical on the relevant ranges. Start from reachable values and use the incumbent to suggest concrete backward requirements.
- [Larger repairs](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7831163041) saved zero writes versus nine for LNS. Include LNS as a direct control.

### First choice for the hybrid

Use a saved beam program as a safe fallback and as a sequence of physical states. Start a pulse just before a costly helper sequence. Seek a shorter route to a later point where the remaining instructions can run. For a prefix costing g and a retained tail costing t, the connector can use at most U−1−g−t writes. Skip that particular unchanged tail if its distinct missing required inputs exceed this allowance. For example, replacing five writes by four saves one even if the global proof is still far away. A failed rejoin only rules out that attempt. The pulse may keep going toward a different ending.

Test the first promising child immediately. When the lower bound stays flat across many descendants, measure how long the search ignores alternative first moves. A later hybrid can keep a small beam of distinct starting branches and run deep dives from each, returning to the frontier after a fixed work quota. Defer this until traces show concentration. Earlier fixed pauses alone lost.

### Requirements

**R1. State and objective.** A node represents ordered live registers including empty slots, targets ever achieved, remaining legal resources and fixed puzzle rules. A forward arc is one legal arithmetic write, including source registers and destination. A target remains achieved after overwrite. Preserve the actual prefix for replay. Start at the original puzzle or an explicitly fixed prefix. Report these scopes separately.

**R2. Go deep first.** Let U be the shortest replayed complete length, g the cost already paid and n the distinct unseen targets still requiring writes. Seek any finish costing at most U−1. The remaining allowance for extra writes is U−1−g−n. Begin with the full allowance. Rank candidates by likely total length after completion, then shared target reachability, then preservation of useful live values. Use deterministic ties. Keep unexplored siblings for backtracking. The first descent must not wait for full reverse layers or per-child exact solves. Record expansions per CPU second, fraction of work under the dominant first move, bound cuts by depth, distinct states, time to first descent, first complete alternative and first strict improvement.

**R3. Complete by reusing the incumbent.** Work backwards through the saved program to identify which values each remaining segment needs on entry and which targets it covers. During descent try the latest compatible rejoin first. Map live values to physical slots, preserve needed inputs, remove writes made redundant by the prefix, and replay the combined program on the original puzzle. When direct reuse fails, try a bounded one- or two-write connector to missing inputs, then a cheap greedy completion. A failed connector is inconclusive. Retain the original incumbent on every failure. Persist each verified improvement immediately and tighten U for every pending branch.

**R4. Separate estimates from proofs.** Prune when g plus an admissible remaining lower bound reaches U. Start with n. Strengthen it with fully excluded U2 helper budgets from the same live state, rules and outstanding goals. After excluding budgets 0 through k, use n+k+1. Reuse a root bound as a total length floor only. Combine overlapping lower bounds by maximum. For target subsets preserve the full problem's free-target convention when bounding extra helpers. Never sum overlapping helper requirements without a disjointness proof. Cache clean failures only. An identical physical state reached at lower cost dominates a more expensive visit when all future constraints agree. Keep register pressure, learned estimates, restricted joins and sampled menus out of proof pruning.

**R5. Protect exactness.** A prioritized menu may order a complete search. A permanently restricted menu yields a heuristic result. Exact mode must cover all legal alternatives or justify each omission. In particular, unlimited-register target closure is a relaxation. A relaxed witness requires physical allocation and replay. Completion stops a branch only when it attains a valid bound for that branch or remaining alternatives are excluded. A local bound never certifies the root. Return the last valid global bound on timeout. Claim optimality only at matching scope with replayed U=L.

### Key flows and acceptance examples

- **Improvement without proof.** For U=30, g=12 and n=13 the pulse can spend four more helper writes and still improve. A replayed 15-write continuation lowers U to 27 immediately. The same prefix now has room for one extra helper to beat 27. At interruption return 27 even if the global lower bound remains 20.
- **Safe prune.** At that same prefix, excluding helper budgets 0 and 1 proves at least 15 remaining writes. With U=27 that closes the branch. A timeout while testing budget 1 only proves at least 14.
- **Invalid splice.** If the prefix destroyed an input needed by the saved tail, reject the splice unless a legal remapping or connector restores it. Preserve siblings. Do not combine registers from unrelated prefixes.
- **Proof scope.** A proved four-write ending after a fixed prefix may train a future teacher. It proves nothing about cheaper ways to reach other intermediate states.

<!-- ce-section: work-relationships -->
### Parallel research and dependencies

Freeze one common replay checker, case list, incumbents, seeds, accounting and trace format before comparing outcomes. The following owners can design independently. Integrate in this order so each contribution is measurable.

| Priority | Owner | Deliverable and decisive comparison |
|---|---|---|
| 1 | A — deep forward Pulse | DFS with cheap greedy completion. Compare with beam using identical state, menu, ordering features and completion. If DFS repeatedly stalls, test a paused queue only in a later freeze. |
| 1 | B — incumbent reuse | Direct tail splice and bounded connectors. Compare DFS with and without reuse, and give the same reuse to beam. Record which mechanism first shortened the program. |
| 2 | C — exact finish | Use the [indexed four-write proposal](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7842530417) for single-target endings and existing U2 for small multi-target states. Test tiny parity first. Compare extra proofs and CPU separately from score. |
| 2 | D — controls and verification | Reuse existing LNS and frozen incumbents. Independently replay saved best programs and test interruption, repeated states, overwritten goals, insufficient slots and incomplete oracle responses. |

For a future four-core run, allocate one single-thread worker each to DFS+greedy, DFS+reuse, beam+reuse and LNS. Rotate beam+greedy through the next free worker. Give all arms the same pre-existing replayed baseline and retain it on failure. Keep each arm’s subsequent improvements private. The primary screen compares incremental repair from a saved baseline. It cannot answer cold-start constructor parity. Hold C integration until the basic comparison is interpretable. Then compare the winning method with and without C under the same cap. Keep the current DAgger run isolated. A future learned policy may reorder actions after it beats static imitation on unassisted evaluation.

### Proposed screen and decisions

**R6. Cases.** Restrict to already eligible practice training parents, one start per parent in the primary comparison. Freeze up to 12 small development starts with at least two writes of potential saving under the lower bound and a replayable baseline. Include multi-target starts and stratify by helper allowance 2, 3–4 and 5–6. Prefer short whole puzzles where available and report fixed-prefix cases separately. Keep proved cases as correctness controls outside the improvement denominator. Published prior outcomes make this exploratory. Report shortfalls without expanding to large, scored, reserved or evaluation data.

**R7. Cost.** First screen at 30 CPU seconds per arm per case, recording 1, 5 and 30 seconds. Preselect four cases across bands before seeing results to continue uninterrupted to 300 seconds with a 120-second checkpoint. Five arms cost at most 7,200 CPU seconds for 12 cases including the four extensions. Charge setup, candidate generation, completion, oracle calls and verification. Cap optional expensive completions and oracle calls together at 20% of each running budget, with a small first-call allowance charged to the same total. Fall back to cheap completion when depleted. A missing checkpoint is unknown. No free retries.

**R8. Decision rules.** Report paired replayed writes at every checkpoint, time to first improvement with unsuccessful runs right-censored at their caps, incumbent length over time, parent wins/ties/losses, improvement excluding the best parent, and proof counts by scope. Separate rejected outputs and fallback use. Stop for any invalid accepted program, false bound or tiny-reference disagreement. Advance DFS for score only if it beats matched beam and LNS in total writes on the common screen, improves at least three distinct parents over the starting programs and stays ahead of both after removing its largest paired gain against each. If beam benefits equally, retain completion independently. If only proofs improve, keep C as a teacher candidate. If no arm improves, examine candidate coverage and rejoin failures before spending more time.

**Cold-start gate before any replacement.** For a separately approved comparison, start both methods from the same raw puzzle. Give the strongest frozen beam the full T. Give the hybrid T total, including its initial beam phase, replay, Pulse and fallback. Compare at 30 and 300 seconds. Require zero per-parent regressions versus full-budget beam at both checkpoints for a replacement recommendation, plus a positive aggregate saving after removing the largest win. This is an empirical gate on the sample. If it fails, keep beam and label any complementary wins separately. This gate is outside the 7,200-second screen.

**R9. Portfolio relevance.** For a fixed prefix the maximum possible saving is U−g−n. Count overlapping opportunities once. Report the ceiling on the frozen sample and the share captured. Small ending repairs alone cannot establish a 10% portfolio gain. Scaling requires separate approval and evidence of improvements earlier in programs where the absolute headroom is larger.

### Scope boundaries and deferred choices

No new solver defaults, large reverse enumeration, unbounded preprocessing, automatic reruns, scored access or submissions. Defer neural ordering, queue tuning and full-scale bidirectional proof search until the matched controls identify the bottleneck. A future implementation plan must pin the actual case IDs, storage formats and worker commands before execution.

### Paper connections

[Lozano & Medaglia](https://doi.org/10.1016/j.cor.2012.07.008) motivate depth-first propagation with a shared incumbent. [Bolívar, Lozano & Medaglia, §§3.2–3.4](https://doi.org/10.1007/s11590-014-0742-x) motivate completion, pausing and promise ordering. [Lozano, Duque & Medaglia, §4](https://doi.org/10.1287/trsc.2014.0582) motivate bounds indexed by remaining resources. Cabrera et al., supplied bidirectional Pulse paper §3.2, motivate joining compatible partial paths. The Santa-specific adaptation is to rejoin a known feasible tail using physical register requirements.


<!-- santa-research-guidance:7796475587 -->
