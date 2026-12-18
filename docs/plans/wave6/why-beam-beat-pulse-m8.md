# Why beam beat Pulse DFS in M8, and how Pulse chose its next move

Code: `src/santa/target_pulse.py`, `tf_construct()` modes `dfs`, `beam`, `queue` and `promise`. Results: PR comment 7796475587 (dev30, 37 puzzles, 2 s soft wall, lower is better). Beam totalled 7,497 writes and DFS 7,978. DFS went 1 win / 3 ties / 33 losses against the bd_beam_bits control.

## They are different search orders, not "beam plus bounds"
- **Pulse** is depth-first branch and bound. It takes the best child immediately and reconsiders an earlier choice only after the whole subtree below it is finished or pruned.
- **Beam** works layer by layer. At each depth it compares the children of up to W parents together and keeps the best W.
- Both explore the same tree. With unlimited time and safe pruning they reach the same answer. Under a fixed time budget the order of visits decides what gets found, and that is what the M8 test measured.

## Why DFS lost in M8 (from the code)
1. **Its bound was an estimate, not a safe bound.** DFS pruned on `g + h ≥ U`, where `h` is the remaining "bits of work" divided by a rate calibrated on the first greedy rollout. This is not admissible. It can cut good branches and still leave large subtrees open. Pulse's strength depends on strong safe bounds, and the constructor had none. M8's verdict was "revisit with an admissible bound strong enough to prune".
2. **Early commitment.** The tree is roughly 20–40 macro steps deep, with up to 6 children per node. In 2 s, DFS only backtracks within the last few levels. The first decisions, which matter most, are fixed by the first local ranking and never revisited. Beam re-ranks at every depth, so a better branch can take over one layer later.
3. **Different ranking signal.** DFS orders the children of a node by each reduction's local "progress per instruction" score. Beam ranks the whole layer by `f = g + h` (cost so far plus estimated remainder). Beam therefore compares alternatives from different parents on a common scale.
4. **No duplicate merging in DFS.** The same set of pending values reached by a different order is searched again. Beam merges identical states within a layer and keeps the cheapest.
5. **Fewer finished programs.** DFS completes a program only at leaves, after one initial greedy rollout. Beam completes every finished state in each layer, then reruns with double the width while time remains. More complete programs means more chances to lower U.

## How DFS picked its next move
- At each node it generated one layer of candidates: the top K = 3 reverse reductions for each of the `look = 2` largest pending values, so at most 6 children. It ranked them by the local score and descended into the best one first.
- It did **not** look two layers ahead, and it did not try to complete each child before choosing.
- The menu was heuristic: top-K only, not every legal move.
- **`queue` (pause 2 or 4)** expanded 2 or 4 layers, put every resulting node in a priority queue on `g + h`, and resumed from the best. This is the "look two layers, then choose" variant: 7,751 / 7,750. Better than DFS, still behind beam.
- **`promise`** is pause 1, i.e. best-first: 7,751.
- **Exact Pulse** (`exact_search`, used for proofs) is a different engine. It uses the complete reverse menu, optionally sorts by the number of remaining demands, and searches depth-first with iterative deepening on the write budget. It has no lookahead either.

## What the new plan changes (owner 7844216570)
- Forward physical search starting from a verified incumbent.
- An attempt to finish at every step by reusing the incumbent's tail, so improvements appear early.
- Only safe bounds may prune.
- A matched beam that uses the same menu, ordering and completion, so the comparison isolates search order.
- Measurements of how much work sits under the dominant first move, to test point 2 directly.
- Budgets of 30 s and 300 s instead of 2 s.
