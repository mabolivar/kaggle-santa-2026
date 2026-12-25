# Practice LNS screen: design record (owner comment 7859605948 on #1)

**Authority.** Owner comment 7859605948 authorizes the run. The user said in chat on 2026-12-19: "Follow the owner in the PR … The owner in the PR is in charge."

**Inputs.** The frozen, replayed 30 s programs of the three-arm wave (`run/results.jsonl`, commit 997128b).

**Arms.** 270 process CPU-s each, including setup and verification, with LNS seed 1 in every arm:

| Arm | Starting program | LNS | Question |
|---|---|---|---|
| ctrl | A | unchanged `value_lns` | shared control |
| C | C (A/B/C winner) | unchanged `value_lns` | how much of C's construction gain survives repair |
| modA | A | `value_lns_sq` | modified repair alone |

**What `value_lns_sq` changes.** It is a copy of `value_lns` with one addition to regrow. After b0 and b1 fail for a value u, it offers, before b2:
- nearby squares: floor or ceiling root q, u = q·q ± c;
- near sums of two resolved required targets: u = (a+b) ± c.

Rules for the new option:
- Operands must be resolved or one pair step from resolved values (P1).
- Every new value is a charged helper, within the move's helper budget.
- Acceptance, scheduling, register checks and the final physical replay are unchanged.
- The two changes are not combined with each other.

**Budget.**
- Numba kernels are compiled in the parent before forking, outside every arm's budget.
- Each worker's whole rusage CPU must be ≤ 270 s, with no tolerance.
- The LNS wall deadline leaves 6 s of headroom.

**Stop rules.** The wave stops on a budget breach, an input mismatch, an output longer than its input, or an incomplete worker.

**Report.**
- before and after writes per arm, paired against ctrl;
- wins, ties and losses, plus largest-win sensitivity, and CPU.

**Not run here.** The confirmation batches on 120 more practice parents are deferred, because the full scored pass (owner comment 7859624954) has priority.
