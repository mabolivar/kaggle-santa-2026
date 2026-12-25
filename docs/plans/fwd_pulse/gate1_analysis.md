# Gate 1: what the finished cases show

- **Sources:**
  - `gate1/results.jsonl`: 5,430 tiny cases + 56 certificates, from the 3eb060e engine (before U8).
  - `gate1_rerun/*/results.jsonl`: 5 certificates, same engine.
  - `gate1_u8/results.jsonl`: the last 5 certificates, from the f67bd99 engine (U8: compact queue, forced target writes, 3M-state queue cap).
- **Engine scope:** 61 certificates ran on the pre-U8 engine; only 5 ran on U8. A full gate 1 rerun on the U8 engine has not been done; it is the exact session's first approval request.

## Verdict

- **Gate 1 passes its pass rule** (plan, Verification Contract):
  - 0 disagreements on 5,430 tiny cases;
  - 66 of 66 certificates with L ≤ certified ≤ U;
  - 58 of them proved at the certified length;
  - every program replays.
- **The 8 unproved certificates** all have h = 4.
- **Engines are mixed:** a single-engine rerun on U8 is the exact session's first approval request.

## Correctness
- **Tiny cases:** all 5,430 match brute force and are proved.
- **Certificates:** all 66 satisfy L ≤ certified ≤ U, and every program replays. 58 are proved at the certified length. The 8 unproved are 3 CPU-capped runs on the pre-U8 engine and 5 U8 reruns.

## Where the time goes
- **Most proofs are immediate.** 46 of the 58 proofs took under 0.2 s: the first greedy completion, or the root's first `decide` call, settled them.
- **The 12 slow proofs (1.6–238 s) and the 3 capped cases share one pattern:**
  - Pulse expands the root once (dive 2).
  - It then calls `decide` on each of the root's 150–2,750 children in a fixed order, by value. Almost every call is interrupted at its 2,000-node limit.
  - The certified program arrives from one `decide` call that turns out feasible. No optimal program in these cases came from the forward queue reaching a goal, and none came from completion after the first one.
- **Bound found early, program found late.** In 4 of the slow proofs, L reached the certified length almost at once, and the proof waited only for the program:

  | Certificate | L reached certified | Optimal program found | `decide` calls | Interrupted |
  |---|---|---|---|---|
  | practice_0178@81 | 0.07 s | 13.7 s | 181 | 180 |
  | practice_0086@141 | 0.10 s | 17.7 s | 171 | 170 |
  | practice_0004@115 | 0.17 s | 44.9 s | 510 | 509 |
  | practice_0108@102 | 0.15 s | 233.5 s | 2,347 | 2,346 |

  The same holds for 2 of the capped cases. On practice_0200@122, L was 5 = certified after 180 s, but U was 13. On practice_0010@124, L was 5 after 198 s, but U was 14.
- **Program found early, bound found late.** Only practice_0192@110 (program at 0.02 s, proof at 113 s) and practice_0118@33 (0.4 s, 1.6 s).
- **Both late:** practice_0018@312, 0087@217, 0104@201, 0184@215 and 0074@191.

## The 3 capped cases
- Their best program (13, 14 and 21 writes, against a certified 5) is the very first greedy completion. Pulse never improved on it.
- Every `decide` call was interrupted, so nothing was pruned.
- The forward queue grew to 2.1–2.5 million states. This growth is what ran 3 other certificates out of memory.

## Proof cost by helpers needed (h = certified − missing targets)

h is the number of non-target values the optimal program must create. The number of missing targets n is the first L in each `search_trace` (the root ψ). It is 1 on every certificate with h = 4.

| h | Certificates | Proved | CPU to proof |
|---|---|---|---|
| 0 | 7 | 7 | all under 0.02 s |
| 1 | 27 | 27 | all under 0.07 s |
| 2 | 10 | 10 | all under 0.3 s |
| 3 | 12 | 12 | 3 under 0.1 s; 9 took 14–238 s (median 41 s over all 12; 63 s over the 9 slow ones) |
| 4 | 10 | 2 | 1.6 s and 113 s; the other 8 were capped |

- **Exact labels are cheap up to h = 2 (under 0.3 s), mostly costly at h = 3 (14–238 s for 9 of 12), and mostly out of reach at h = 4 (2 of 10 proved within 300 s).**
- **Caveat:** these are suffix states with 1–5 missing targets. The cost on whole-puzzle states, with many missing targets, is unmeasured.
- **The 19 slow certificates** (CPU > 1 s, or capped), used by forward U9:
  - h = 3: practice_0004@115, 0018@312, 0074@191, 0086@141, 0087@217, 0104@201, 0108@102, 0178@81, 0184@215;
  - h = 4: practice_0002@230, 0010@124, 0030@127, 0032@121, 0076@297, 0090@145, 0118@33, 0187@188, 0192@110, 0200@122.

## U8 rerun of the 5 unfinished certificates (f67bd99 engine)

| Certificate | U | L | Certified | CPU | Stopped by |
|---|---|---|---|---|---|
| practice_0090@145 | 14 | 4 | 5 | 226 s | queue cap (3M states) |
| practice_0187@188 | **5** | 4 | 5 | 232 s | queue cap |
| practice_0032@121 | 18 | 4 | 5 | 250 s | queue cap |
| practice_0030@127 | 14 | 3 | 5 | 268 s | queue cap |
| practice_0002@230 | 17 | 3 | 5 | 286 s | CPU cap (2.64M states queued) |

- **The memory fix holds:** all 5 that crashed or never ran before now finish with valid bounds. Peak memory was not measured.
- **The queue cap fired before the 300 s CPU cap** on 4 of them, at 226–268 s. The fifth hit the CPU cap at 286 s.
- **Total CPU:** 1,261.5 s; 0 failures, 0 incomplete.
- **Forced target writes never fired** (`forced` = 0). With one missing target, it was never one write away from an expanded state.
- **Every `decide` call was interrupted** (1,935–2,151 calls per certificate, 0 feasible).
- **practice_0187@188:** the first greedy completion was already optimal (U = 5 at 0.014 s), but the proof never closed: L stayed 4. Here the bound side is the bottleneck, not the program.
- **The other 4:** the program found is the first greedy completion, never improved.

## Caveat on the ordering headroom

The "181 calls → about 1" estimate below compares against the default `decide` node limit of 2,000 per child. A single call at the root with a larger or doubling node limit may find the same program as fast as a perfect order. That baseline has not been run. It must be measured before ordering is credited with any headroom, and it is the first check in the exact session's U9.

## What this means for the open paths
- **Move ordering (plan 2026-12-18-1748) may have headroom (unverified, see the caveat above).** The table above shows that most of the slow proofs are a search for the one child whose `decide` call succeeds among hundreds of children. If that child were tried first, practice_0178@81 would need about 1 call instead of 181. This is an upper bound: it assumes the right child's call succeeds just as quickly when it comes first.
- **The ordering that matters is the order in which children get their `decide` call** inside a dive, not only the heap order. Forward U9 hooks both.
- **Gate 1 is a correctness gate.** It reproduces known certificates and shows no gain on the 151,941 portfolio.

## Implications for the DAgger + Pulse cycle (plan 2026-12-18-1749)
- **Label horizon.** Exact labels are cheap with 1–3 writes left (under 0.2 s). They become uncertain with 4–5 writes left (minutes, or none within 300 s). The largest affordable helper count h still has to be measured.
- **Label form.** Use one optimal move per state. Do not label every child: that costs one `decide` call per child, 150–2,750 calls on the hard states, most of them interrupted. Exact negatives only where the all-optima mode is cheap (h ≤ 2). An exclusion inside `_lb_full` is relative to the incumbent, so it does not prove a child is non-optimal (DAgger plan R4).
- **Two uses of the policy, both feeding Pulse.**
  - It orders the children before their `decide` calls.
  - It supplies the first incumbent, in place of the greedy completion (13–21 writes against a certified 5), so the bound can prune.
- **Cycle.** Pulse labels small residuals, the policy speeds Pulse up, and Pulse then labels larger residuals, as in retrospective imitation. Gate 1 supports the first step.
- **Main risk.** Learner rollouts on large puzzles get labels only near the end, so the early choice of which helpers to build may never be labelled. Mitigations: grow the instance size in a curriculum, use anytime (unproved) labels flagged as weaker, or accept a policy that helps only in the final phase.
- **Labels are trustworthy.** Gate 1 had no wrong answers. When Pulse cannot settle a state it abstains, so the risk is coverage rather than noise.
- **Suggested order.**
  1. Measure the decide-budget baseline, then the oracle-ordering headroom, on the 19 slow gate 1 cases (forward U9).
  2. Use the ranker both as Pulse's ordering and as its first incumbent.
  3. Run DAgger with the label horizon set where Pulse proves within about 1 s.
  4. Run gate 2 to check scaling.
