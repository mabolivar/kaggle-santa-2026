import re
s=open('exactness_analysis.md').read()
new=r'''**Method** (`e9.py`). Same mid-run states as Experiment 1. F3 was built as (F2 op S) ∪ (P op P); the diamond and self-op shapes were left out, so the F3 used is a subset of the true one. For each target t, iterate x over one stored set and look up `t − x`, `t + x` and `t / x` in the other. A hit in F_i op F_j is a valid plan of cost at most i + j + 1 (the two halves need not share anything). **[measured]**

| Puzzle (limit) | \|F3\| | Build time (numpy) | Query time per target | Targets with a plan ≤ 7 | Costs found | v2 cost, same targets |
|---|---:|---:|---:|---:|---|---|
| practice_0005 (40-bit) | 5.1·10⁶ | 22 s | 0.5 s | **4 of 5** | 6, 7, 7, 7 | 10, 12, 10, 9 (and 12 for the miss) |
| practice_0008 (50-bit) | 6.4·10⁶ | 28 s | 0.9 s | 0 of 5 | none | 14–18 |
| practice_0018 (60-bit) | 9.8·10⁶ | 39 s | 1.3 s | 0 of 5 | none | 14–21 |

Witness counts for the 40-bit puzzle: F2 op F2 (cost 5): 0 for all five targets; F3 op F2 (cost 6): 5 plans, all for one target; F3 op F3 (cost 7): 10–40 plans for each of four targets.

**Reading.**
- For 40-bit targets the split finds plans 2–5 instructions shorter than v2 (27 instead of 41 instructions on those four targets, −34%). This is a direct counter-example to "per-target search pays little".
- The hit rate follows the counting estimate |F3|² / range: 2⁴⁴·⁶ / 2⁴⁰ ≫ 1 for the 40-bit puzzle, 2⁴⁵·² / 2⁵⁰ ≈ 0.04 for the 50-bit one, 2⁴⁶·⁴ / 2⁶⁰ ≈ 10⁻⁴ for the 60-bit one. So the effective rate from these states is about 5.7 bits per instruction (40 bits in 7 steps), against 3.7 today.
- 50- and 60-bit targets need level 8–10 plans. A stored F4 is too large (my estimate: 10⁸–10⁹ values). The practical route is a **residual recursion**: pick x ∈ F3 nearest to t, so that the residual `t − x` is about 23 bits shorter (log₂|F3|), then solve the residual with the same level sets. Predicted cost for a 50-bit target: 3 + 1 + (cost of a 27-bit residual, about 5) ≈ 9, against 14–18 now. **[not verified; a prediction from the measured set sizes]**
- The states used here are whatever v2 left in the registers. A pool chosen on purpose (§6, experiment 6) should do better.

**Projected effect** (estimate, not measured). If independent targets cost bits / 5.7 instructions, the scored independent group (46.7 bits per target on average) would need about 8.2 per target instead of 12.6: roughly −30,000 instructions, 13% of our total. The sample is 15 targets on 3 puzzles; treat the figure as an order of magnitude.'''
assert 'RESULTS_E9_PLACEHOLDER' in s
s=s.replace('RESULTS_E9_PLACEHOLDER',new)
s,n=re.subn(r'A meet-in-the-middle search over \*all\* operations is a different oracle\..*?\|\n',
 'A meet-in-the-middle search over *all* operations is a different oracle. On a 40-bit independent puzzle, a tree split over stored level sets found plans of cost 6–7 for 4 of 5 targets, where v2 needs 9–12. It found nothing ≤ 7 for 50- and 60-bit targets (§3.2.1). |\n',s,flags=re.S)
assert n==1
old2='| See §3.2.1 for the measured hit rates; this is the only item with a route to a large cut on independent (85,928 instructions today) |'
assert old2 in s
s=s.replace(old2,'| measured: 27 instead of 41 instructions on four 40-bit targets. Projected with residual recursion: about −30,000 on the scored set (−13%), **not verified** |')
open('exactness_analysis.md','w').write(s)
