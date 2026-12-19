# modA confirmation: verdict (2026-12-19)

**Result: not confirmed.** The run stopped by rule after 24 pairs because cumulative net savings were nonpositive (−41). On new eligible practice parents, modified repair (square and target-sum) is worse than unchanged value LNS.

| 24 pairs (2 batches) | Total writes |
|---|---|
| A input (30 s) | 5,156 |
| ctrl: A + value LNS, 270 s | 4,468 |
| modA: A + modified LNS, 270 s | 4,509 |

- **modA against ctrl:** 9 wins, 2 ties, 13 losses; net −41 writes; −45 after removing modA's largest win; largest regression 13 writes.
- **By batch:** batch 1 net −15 (5/0/7); batch 2 net −26 (4/2/6).
- **Screen against confirmation:** the screen (+3 on 12 parents of 21–117 writes) does not hold on larger parents (A inputs of about 200–340 writes).

**Integrity and budget.**
- 72 rows: 24 A constructions and 48 LNS runs, all replayed.
- 0 budget breaches: A at most 29.07 s against 30; LNS at most 263.1 s against 270.
- 13,297.8 CPU-s in total.
- Inputs were hash-matched within each pair, with seed 1 in both arms.

**Coverage.**
- 24 of the 120 frozen IDs completed. The other 96 are deferred, not run, because of the stop rule.
- The run stopped at 13:40 UTC with all workers shut down.
- Practice only, isolated from scored artifacts. No C, U14–U17, production or DAgger change.

**Files.** Raw results: `run/results.jsonl`; analysis: `analyze.py`, output in `run/analysis.txt`.
