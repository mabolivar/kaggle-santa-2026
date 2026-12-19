# Three-arm practice comparison: verdict (2026-12-19)

Owner design: comment 7859550127 on #1. Approval: `APPROVAL.md`. Raw results are in `run/results.jsonl`; the analysis is `analyze.py`, with its output in `run/analysis.txt`.

**Run.** Commit 997128b, frozen export, 36 of 36 jobs on 4 workers with arm order rotated per parent. The wave never stopped.

**Budget.**
- Whole-worker rusage CPU was at most 29.169 s against the 30 s cap, with no tolerance and 0 breaches.
- Total 1,045.4 CPU-s against 1,080.
- Join CPU per arm was at most 0.51 s against its 3 s allowance.

**Integrity.**
- Every final program and every seed program replayed correctly.
- Inputs matched their hashes.
- B and C seeds were identical on all 12 parents.

## Initial programs (physically replayed)
| Arm | Total | Max initialization CPU |
|---|---|---|
| A | 612 | 0.024 s |
| B = C | 611 | 0.029 s |

The B recipes change the calibration rollout:
- better on 0006 (27 against 32), 0116 (76 against 81) and 0166 (48 against 49);
- worse on 0114 (58 against 56), 0186 (131 against 125) and 0198 (41 against 39).

## Totals by checkpoint
| Arm | 1 s | 2 s | 5 s | 15 s | 30 s |
|---|---|---|---|---|---|
| A (matched beam) | 559 | 553 | 551 | 548 | 545 |
| B (A + recipes) | 561 | 557 | 547 | 544 | **541** |
| C (B + early join) | 544 | 543 | 540 | 538 | **534** |

A reproduces the early-join control exactly (559 at 1 s, 545 at 30 s), as expected for a deterministic beam.

## Paired results
| Pair | 1 s | 2 s | 5 s | 15 s | 30 s W/T/L | 30 s saving | Excluding largest win |
|---|---|---|---|---|---|---|---|
| B − A | 4/4/4, +2 | 3/4/5, +4 | 5/5/2, −4 | 4/7/1, −4 | **4/8/0** | −4 | −3 |
| C − A | 10/2/0, −15 | 10/1/1, −10 | 8/4/0, −11 | 8/3/1, −10 | **8/4/0** | −11 | −9 |
| C − B | 8/4/0, −17 | 9/3/0, −14 | 8/3/1, −7 | 6/6/0, −6 | **6/6/0** | −7 | −5 |

**Join attribution (C).**
- All six of C's 30 s wins over B (0006, 0114, 0116, 0159, 0186, 0198) ended on an incumbent that a verified join program reached first.
- Probes per parent: 67–155.

## Per parent at 30 s (A, B, C)
| Parent | A | B | C |
|---|---|---|---|
| 0006 | 28 | 27 | 26 |
| 0024 | 30 | 29 | 29 |
| 0114 | 48 | 48 | 47 |
| 0116 | 66 | 66 | 64 |
| 0118 | 35 | 35 | 35 |
| 0136 | 48 | 48 | 48 |
| 0146 | 37 | 37 | 37 |
| 0159 | 28 | 28 | 27 |
| 0166 | 42 | 41 | 41 |
| 0170 | 28 | 28 | 28 |
| 0186 | 117 | 117 | 116 |
| 0198 | 38 | 37 | 36 |

## Decision under the owner's rule
1. **B qualifies against A:** 30 s, 0 regressions, −3 after excluding its biggest win.
2. **C qualifies against A:** 0 regressions, −9 excluding its biggest win.
3. **C also passes the same rule against B:** 0 regressions, −7, and −5 excluding its biggest win. **So C is the preferred candidate** for a later LNS evaluation.

- **Early checkpoints:** B alone is worse than A at 1–2 s (+2 and +4) and better only from 5 s on. The join more than covers that.
- **Size:** C − A at 30 s is −11 over 12 parents, about 2.0% of 545.
- **Context only:** the owner's scenarios (full transfer of 4/545 ≈ 1,115 writes) are not results. Only improvements that survive LNS and beat each puzzle's existing incumbent can reduce the verified 151,941.

**Stopped after the report.** No LNS run, scored access, default change, DAgger change or submission.
