# A2 and A1 verdict (owner comment 7857388132 on PR #1)

- **Run:** 12 gate 2 practice parents.
  - A2: 4 arms × 75 CPU-s.
  - A1: 2 arms × 150 CPU-s.
  - 72 jobs in total: 17 in `results.jsonl` and 55 resumed after a container restart in `part2/`. The algorithm code is identical in both parts.
  - Total 7,022 CPU-s (1.95 CPU-h, under the 2.0 CPU-h ceiling).
- **Integrity:**
  - 72 of 72 jobs complete.
  - Every program was replayed independently with `check_program`: 0 mismatches.
  - 0 cap violations, 0 wall-clock stops.
  - Shared inputs match: every A2 arm started from the same calibrated seed on each parent.
  - Peak memory was at most 203 MB per job.

## Total replayed writes over the 12 parents (lower is better)

| Arm | 1 s | 30 s | Cap |
|---|---|---|---|
| A2 `prod_beam` (production widening beam) | 558 | 545 | **538** |
| A2 `beam` (matched beam) | 559 | 545 | 539 |
| A2 `dfs` (ranked DFS) | 596 | 593 | 592 |
| A2 `dfs_recipe` (DFS, generator order) | 607 | 604 | 604 |
| A1 `numeric` (forward DFS) | 612 | 612 | 612 |
| A1 `ranked` (forward DFS, helper ranking) | 612 | 612 | 612 |
| *Shared seed (first greedy rollout)* | | | *612* |
| *Gate 2 B+L at 300 s, for reference* | | | *457* |

| Parent | prod_beam | beam | dfs | dfs_recipe | A1 numeric | A1 ranked | Seed |
|---|---|---|---|---|---|---|---|
| practice_0006 | 27 | 28 | 31 | 31 | 32 | 32 | 32 |
| practice_0024 | 30 | 30 | 31 | 31 | 32 | 32 | 32 |
| practice_0114 | 48 | 48 | 55 | 55 | 56 | 56 | 56 |
| practice_0116 | 66 | 66 | 72 | 80 | 81 | 81 | 81 |
| practice_0118 | 35 | 35 | 37 | 40 | 40 | 40 | 40 |
| practice_0136 | 48 | 48 | 55 | 55 | 55 | 55 | 55 |
| practice_0146 | 37 | 37 | 42 | 42 | 43 | 43 | 43 |
| practice_0159 | 27 | 27 | 29 | 28 | 29 | 29 | 29 |
| practice_0166 | 42 | 42 | 46 | 49 | 49 | 49 | 49 |
| practice_0170 | 28 | 28 | 30 | 30 | 31 | 31 | 31 |
| practice_0186 | 114 | 114 | 125 | 124 | 125 | 125 | 125 |
| practice_0198 | 36 | 36 | 39 | 39 | 39 | 39 | 39 |

## A2: going deep loses to beam; ranking helps DFS a little
- **Matched beam against production beam:** 11 ties and 1 loss (practice_0006: 28 against 27); totals 539 against 538, identical at 30 s.
  - The matched routine reproduces production up to tie-breaking. It completed fewer terminals on 2 parents (for example 7,541 against 7,866 on practice_0006), because it ranks and de-duplicates siblings before merging.
- **Ranked DFS against production beam:** 0 wins, 0 ties, 12 losses (592 against 538).
  - **A2 does not advance as a beam replacement.** The owner's rule required zero regressions.
- **Ranked DFS against recipe-order DFS (ranking with traversal fixed):** 3 wins, 7 ties, 2 losses; 592 against 604.
  - The advantage survives removing the largest win (practice_0116, 8 writes): 4 writes remain.
  - So the g + h ranking helps inside DFS, but not enough to matter against beam.
- **Why DFS loses:**
  - It completes far more terminals than beam (33k–246k per parent against 0.7k–11k), but they all lie in one subtree under its first choices.
  - It improved on the seed on 8 of 12 parents (ranked) and never reached beam's quality.
  - Most nodes ended at the safe cut g ≥ U (up to 3.5M cuts on practice_0159).
  - Beam's breadth at each layer is what finds the better programs.

## A1: forward DFS never improves on the seed; the ranking is inert
- **Both arms returned exactly the seed on all 12 parents** (612 = 612). That is 0 improvements, even with 67k–74k completions spread over the run.
- **Ranked against numeric:** 12 ties. The owner's rule judges the ranking against its numeric control first; it does not win there, so there is no ranking finding to retain.
- **Why the ranking is inert:**
  - On most states no reachable helper puts a missing target one write away. Zero-hit states were 96–100% of ranked states on 9 parents (for example 145,566 of 151,629 on practice_0006).
  - Only practice_0024 (35%), 0170 (12 of 103,114) and 0198 (57%) had zero-hit shares well below that, and even there the result did not change.
  - The ranked arm also expanded 21–64% fewer states in the same CPU, because the index costs time.
  - This is the failure mode the owner predicted: "a chain can need several helpers before its first hit".
- **Bounds:** A1's L is 8–16 per parent (the number of missing targets plus a little), against best programs of 27–114. No proof is in reach.

## Conclusions
1. **Beam stays the production backward constructor.** Depth-first traversal is worse at matched CPU on every parent, and A2 stops here.
2. **The g + h ranking is a small positive inside DFS** (−12 writes over 12 parents against recipe order), but it is irrelevant while DFS loses to beam.
3. **Forward DFS on value sets is not a constructor at whole-puzzle scale.** One-write unlock information is almost always empty. A useful forward ranking would need multi-step lookahead (helpers that start a chain toward a target), and that is not tested here.
4. **Every arm is far behind beam + LNS** (gate 2: 457 at 300 s). There is no portfolio recommendation and no change toward 136,746.
5. **No DAgger label changes** follow from these results, per the owner's rule.
