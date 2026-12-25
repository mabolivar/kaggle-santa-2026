# Fixed early join against matched beam: implementation reading (not approved, not run)

**Source.** Owner comment 7859039950 on #1, saved in `../owner_comments/`. It follows:
- 7858644021, which closes A2/A1 and says "stop here";
- 7858800456, the narrow-opening proposal.

The owner marks the early join as the priority test. The narrow opening stays a proposal only.

**Status.** The owner answered the questions in 7859234326; see `APPROVAL.md`. The user authorized building and one run in chat. Implementation: `src/santa/early_join.py`, `tests/test_early_join.py`, `scripts/early_join_run.py`. Where the answers differ from the reading below, the answers govern. In particular, the join budget is a fixed 3 CPU-s per arm, not 10% of elapsed CPU.

## Test as proposed
| Item | Value |
|---|---|
| Puzzles | the 12 gate 2 / A2 practice parents (`../a1a2/config.json`) |
| Arms | A2 matched beam (control, `run_matched_beam` unchanged) and matched beam with the join (treatment) |
| Budget | 30 process CPU-s per arm per parent, including setup, joins and replay: 720 CPU-s in total |
| Checkpoints | 1, 2 and 30 s |
| Report | paired replayed writes; join CPU; final wins attributable to joins; wins, ties and losses |
| Advance rule | 0 regressions at 30 s, and savings that remain after removing the largest win |
| Stop | on a verification, seed or budget mismatch |

## Our reading of the treatment
The open points below are posted as questions on #10.

1. **When a join is probed.**
   - In each beam layer, after demand-set deduplication and stable g+h ranking, take the highest-ranked candidate cut by the width (the "first discarded").
   - Probe it at most once per distinct residual demand set D per puzzle, and only if max(D) ≤ 1,024.
2. **The forward probe.**
   - Live set = the starts.
   - Closure: repeatedly write any demand in D that is one `pair_results` move from the live set.
   - If D is still uncovered, add one helper (any `pair_results` value of the live set that is ≤ limit and not already present), then close again.
   - Keep the 4 best live sets per helper level, ranked by fewest remaining demands, then lowest sum of bit lengths of the missing demands. Identical sets are merged.
   - At most 2 helpers. Stop at 12 ms CPU per probe.
3. **Joining.**
   - On coverage, the program is the forward witness followed by the candidate's backward steps in execution order.
   - Allocate it with the frozen allocator, replay it, and keep it only if it is strictly shorter than the incumbent.
   - The beam itself never changes. A failed join prunes nothing.
4. **Budget.** Join CPU is capped at 10% of the arm's elapsed CPU. A probe that would exceed the cap is skipped and counted.

## Risk to check in the first report
- **The eligibility rule may rarely fire on practice puzzles.** The synthetic evidence used starts {1,2,3,5} with 16–20 targets in [10⁶, 10⁸). The 12 parents have:
  - 7–15 targets;
  - starts from {5,14} up to six values of 120–392 (0116) and larger (0186);
  - target maxima from 2.5·10⁴ (0170) to 9.8·10¹¹ (0186).
- So max(D) ≤ 1,024 depends on how deep beam gets.
- **The report will count eligible layers and probes per parent.** A parent with zero probes is a structural tie, and the report will mark it that way.
