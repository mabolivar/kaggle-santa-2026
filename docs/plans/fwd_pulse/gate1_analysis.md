# Gate 1: what the finished cases show (61 certificates and 5,430 tiny cases)

Sources: `gate1/results.jsonl` and `gate1_rerun/*/results.jsonl`, using the gate 1 engine from before U8. Five certificates are still unfinished; they are being re-run with U8 in `gate1_u8/`.

## Correctness
- **Tiny cases:** all 5,430 match brute force and are proved.
- **Certificates:** all 61 finished certificates satisfy L ≤ certified ≤ U, and every program replays. 58 are proved at the certified length. 3 stopped at the 300 s cap.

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

## What this means for the open paths
- **Move ordering (plan 2026-12-18-1748) has headroom.** The table above shows that most of the slow proofs are a search for the one child whose `decide` call succeeds among hundreds of children. If that child were tried first, practice_0178@81 would need about 1 call instead of 181. This is an upper bound: it assumes the right child's call succeeds just as quickly when it comes first.
- **The ordering that matters is the order in which children get their `decide` call** inside a dive, not only the heap order. Plan U1 should hook both.
- **Gate 1 is a correctness gate.** It reproduces known certificates and shows no gain on the 151,941 portfolio.

## Implications for the DAgger + Pulse cycle (plan 2026-12-18-1749)
- **Label horizon.** Exact labels are cheap with 1–3 writes left (under 0.2 s). They become uncertain with 4–5 writes left (minutes, or none within 300 s). The largest affordable helper count h still has to be measured.
- **Label form.** Use one optimal move plus any moves proven bad. Do not label every child: that costs one `decide` call per child, 150–2,750 calls on the hard states, most of them interrupted.
- **Two uses of the policy, both feeding Pulse.**
  - It orders the children before their `decide` calls.
  - It supplies the first incumbent, in place of the greedy completion (13–21 writes against a certified 5), so the bound can prune.
- **Cycle.** Pulse labels small residuals, the policy speeds Pulse up, and Pulse then labels larger residuals, as in retrospective imitation. Gate 1 supports the first step.
- **Main risk.** Learner rollouts on large puzzles get labels only near the end, so the early choice of which helpers to build may never be labelled. Mitigations: grow the instance size in a curriculum, use anytime (unproved) labels flagged as weaker, or accept a policy that helps only in the final phase.
- **Labels are trustworthy.** Gate 1 had no wrong answers. When Pulse cannot settle a state it abstains, so the risk is coverage rather than noise.
- **Suggested order.**
  1. Measure the oracle-ordering headroom on the 15 slow gate 1 cases (move-order U1).
  2. Use the ranker both as Pulse's ordering and as its first incumbent.
  3. Run DAgger with the label horizon set where Pulse proves within about 1 s.
  4. Run gate 2 to check scaling.
