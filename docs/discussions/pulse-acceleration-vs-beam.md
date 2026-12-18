# Pulse with acceleration strategies vs beam search

Status: discussion opener. No experiment is queued.

## The question
Bolívar, Lozano & Medaglia ([doi:10.1007/s11590-014-0742-x](https://doi.org/10.1007/s11590-014-0742-x)) describe Pulse acceleration strategies for the WCSPP with replenishment. As cited in our plans, §§3.2–3.4 cover:
- completion;
- pulse queueing (pause each pulse after a fixed depth and resume the most promising one);
- best-promise ordering.

With queueing, Pulse explores a frontier of partial paths ranked by promise, which is close to what a beam does, while keeping Pulse's bounds, dominance and the incumbent. **So why do we keep beam as the constructor instead of a properly accelerated Pulse?**

## What we actually tested (M8, PR #1 comment 7796475587)
Setup: 37 dev puzzles, 2 s soft wall per puzzle, one shared reverse recipe generator and one completion routine. Lower total is better.

| arm (`target_pulse.tf_construct`) | total writes |
|---|---:|
| `beam`: layer beam on g + h, width 6, doubled and rerun while time remains | **7,497** |
| `queue`, pause 2 / pause 4: Pulse with pulse queueing | 7,751 / 7,750 |
| `promise`: queueing with pause 1, i.e. best-first | 7,751 |
| `dfs`: plain Pulse DFS | 7,978 |

## Why that result does not settle the question
The M8 Pulse arms were missing the parts that make Pulse strong. From `src/santa/target_pulse.py`:
1. **No admissible bound.** Pruning and queue order use `g + h`. Here `h` is the remaining bit-work divided by a rate calibrated on the first greedy rollout. That is an estimate, so its cuts are not safe and it is weak exactly where Pulse needs strength.
2. **No dominance.** Queue mode keeps the *first-seen* g per demand set. With the default `reopen=False`, a later, cheaper arrival at the same state is **rejected** (`rejected_cheaper`). Beam keeps the cheapest arrival per state within a layer.
3. **Heuristic menu.** Children are the top K = 3 reductions of the 2 largest pending values only. This is not a complete move set, so no arm could prove anything, and Pulse's proof advantage was unused.
4. **Short budget.** At 2 s, depth-first commitment dominates. The first decisions are never revisited. Pulse's pruning only pays off when a safe bound closes large subtrees.
5. **Different ranking signal.** DFS ordered a node's children by a local progress-per-write score. Beam and the queue ranked by `g + h`.

So M8 compared a tuned beam against a Pulse without its accelerators. The paper's version — safe bounds by remaining resource, dominance, queueing with promise ordering, completion that updates the incumbent — was never implemented on the real constructor. A fuller write-up is in `wave5/integration:docs/plans/wave6/why-beam-beat-pulse-m8.md`.

## What exists that a proper Pulse could reuse
- **Safe bounds indexed by the remaining budget:** the exact U2 helper exclusion (`helper_pulse`, `pulse_bounds`). E used it today to prove 66 certificates on practice.
- **Dominance and failure memo:** `exact_search(memo=True, dominance=True)` in `target_pulse.py`.
- **Incumbent completion and tail reuse:** proposed in the Anytime Pulse plan (PR #1 comment 7844216570).

## Proposed discussion points
1. Which of the paper's strategies map to our state? Is the resource "remaining writes", the "register pressure", or both?
2. Can queueing with a **safe** `g + LB` ordering plus true dominance (keep the cheapest arrival) close the gap to beam at matched CPU?
3. Should the comparison be at 30 s and 300 s rather than 2 s, as the Anytime Pulse plan proposes?
4. If accelerated Pulse matches beam on quality, its extra value is anytime incumbents plus proofs. Is that enough to replace beam, or should we keep both?

## Open item
I have not read the paper itself. The strategy descriptions above come from our plan documents. If you add the PDF or its key sections to `research/`, I will check that the mapping is faithful.
