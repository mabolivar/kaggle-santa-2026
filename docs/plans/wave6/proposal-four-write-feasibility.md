# Proposal (future freeze only): exact four-write feasibility without value-range enumeration

Source: owner comment 7842530417 (saved alongside). **Not authorized to run.** X is closed under the frozen gates, and no further searches are authorized.

## Target cases
practice_0183@250 and practice_0040@177 (band 3–4, n = 1). Both have L = 4 and replayed U = 5. A single decision at four writes settles either case.

## Method
- Index all one-write results from the actual live set A.
- For each possible first write x, reuse that index and add only results involving x.
- For every second write y, let B = A ∪ {x, y}.
- A final two-write completion needs a penultimate value that appears in both:
  - the one-step results from B; and
  - the inverse operands of the target against B, including self-pairs and both operand orders.
- Probe the existing index, plus pairs involving y, on demand.
- Precompute the target inverse against A once; update it only for x and y.
- Check earlier finishes as well.
- Keep each prefix separate.

This specializes the current last-helper test by reusing indexes across prefixes, so it never scans arbitrary values up to the puzzle limit.

## Outcomes
| outcome | meaning |
|---|---|
| complete relaxed miss | L rises to 5, so L = U = 5 is proved |
| hit | counts only after a legal physical replay at 4 writes |
| allocation failure or interruption | the case stays open |

## Gates before any future benchmark
- Independent tiny-BFS parity.
- Work compared against the existing U2, including preprocessing.
- Stop on any discrepancy, or if index reuse fails to reduce total CPU at matched coverage.
