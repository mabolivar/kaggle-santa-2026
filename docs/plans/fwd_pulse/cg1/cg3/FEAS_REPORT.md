# CG-3 reconstruction feasibility test: result OPEN (timeout at 113, bound 87)

Approvals: the owner approved the test (7877916824). The user approved one relaunch in chat after attempt 1 aborted before solving (blocker 7877935518).

## Setup
- **Instance:** practice_0030. One run on 1 core, cap 600 CPU-s including children and replay.
- **Pool:** `pool_round19.json`, unchanged. Verified before solving: 1,074 unique recipes, canonical SHA-256 `06470472…8931`.
- **Model:** the integer model built by `cg2_owner.solve_master` (frozen at bb13609). The proto check confirmed the model was identical. Objective min Σy, archived-113 control hint (113 recipes, all in the pool), 1 worker, seed 1.
- **Replay:** a solution callback would have replayed any incumbent of 112 or fewer in 48 registers.

## Result
| item | value |
|---|---|
| status | FEASIBLE (time limit 573.2 s) |
| incumbent / model length | 113 (the hint itself; no other incumbent found) |
| best bound | 87 (68 at start) |
| model ≤ 112 found | no; no schedule attempted, so no replay or output hash |
| CPU | 571.52 s (this run) + ~0.8 s (aborted attempt 1) = ~572.3 s of 600 |
| local shutdown | no process running |

## Conclusion
**Whether this reconstructed pool contains a program of 112 or fewer writes remains open.** The solver neither found such a solution nor proved that none exists: the bound reached only 87. No infeasibility claim and no claim about the original pool are made. The historical identity question also remains open. Workers are stopped.

## Closure (owner 7878094637)

P1 is closed as unresolved. Combined CPU: about 572.32 s. Both logs are preserved (`feas_attempt1/`, `feas/`). No retry and no later phase.

Owner suggestion for a future, separately approved test: impose a hard constraint of 112 writes or fewer and solve for feasibility, before adding any recipes.
