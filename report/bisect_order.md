# Bisection target order (user's idea) and GRASP over target orders

Date: 2026-12-16. Code: `src/santa/bisect_order.py` (fixed orders and the bisection pulse) and `src/santa/grasp.py`
(GRASP). Single process, run on a shared 4-core machine. Practice set: `P[0::4]` (50 puzzles; v2 = 12,364,
reproduced exactly). Scored set: `puzzles[::33][:30]` (30 puzzles), compared against `submissions/v12.csv`.

## 1. Idea and implementation

The targets are sorted. The order is: build the smallest, then the largest, then the median of each open interval,
taken breadth first. Each target is planned from all current values exactly as v2 does it: a Planner price at
budget 300, re-planned at budget 1000 when the price is above 2. The two built endpoints are ordinary operands.

| Variant | Description |
|---|---|
| `pure` | Rank midpoint, breadth first (`dfs=True` takes intervals depth first). |
| `nbr` (w=1, 2) | Builds the cheapest of midpoint ± w. |
| `ends` | Smallest, then largest, then v2's cheapest-next loop. |
| `log` | Target nearest the geometric mean of the interval ends. |
| `force1` | On by default: any target one instruction away is built first. |
| `anchors` | Also tries `hi − d` / `lo + d` with d planned recursively. The Planner only tries `hi − d` when d ≤ t/2. |

**Bisection pulse (`pulse`).** It runs the P5 machinery (`clone_machine`, `complete_from`, `root_machine`) over
orders near the bisection order.
- A state is (machine, queue of open intervals).
- Children are the chosen midpoints of the first W = 4 open intervals, cheapest k = 3. The queue head, i.e. the
  bisection order itself, is always a child.
- Each queued state is completed in bisection order, with psi = g + completion.
- Pruning: g + |remaining| ≥ UB, plus a (values, remaining) transposition table.
- The incumbent is the shorter of bisection and v2.

## 2. Results on practice (50 puzzles, single policy)

| Policy | Total | vs v2 | independent | mixed | multiplicative | shared | s/puzzle |
|---|---:|---:|---:|---:|---:|---:|---:|
| v2 `cheapest_next` | 12,364 | – | 3,067 | 4,225 | 1,760 | 3,306 | 0.75 |
| bisect `pure` | 13,822 | +11.8% | 3,316 | 4,713 | 1,934 | 3,853 | 0.62 |
| `pure`, no force1 | 13,844 | +12.0% | 3,316 | 4,713 | 1,948 | 3,860 | 0.61 |
| `pure` + anchors | 13,858 | +12.1% | 3,325 | 4,727 | 1,932 | 3,868 | 0.64 |
| `pure`, depth first | 13,404 | +8.4% | 3,228 | 4,623 | 1,889 | 3,658 | 0.61 |
| (b) `nbr` w=1 | 13,661 | +10.5% | 3,288 | 4,688 | 1,890 | 3,789 | 0.65 |
| (b) `nbr` w=2 | 13,448 | +8.8% | 3,264 | 4,610 | 1,877 | 3,691 | 0.64 |
| (c) `ends` | 12,570 | +1.7% | 3,071 | 4,266 | 1,827 | 3,400 | 0.75 |
| (d) `log` | 13,862 | +12.1% | 3,257 | 4,720 | 1,971 | 3,908 | 0.63 |
| P5 `p5_pulse_order`, 8 s (same run) | 11,612 | −6.1% | 2,915 | 3,968 | 1,668 | 3,055 | 7.7 |
| bisection pulse, 8 s | 12,320 | −0.4% | 3,059 | 4,202 | 1,754 | 3,299 | 7.5 |
| bisection pulse (`nbr`), 8 s | 12,206 | −1.3% | 3,029 | 4,148 | 1,737 | 3,286 | 7.5 |
| `learned_v2` | 11,256 | −9.0% | 2,763 | 3,836 | 1,703 | 2,948 | 1.7 |
| `ends` vr128 | 10,292 | −16.8% | 2,397 | 3,421 | 1,618 | 2,850 | 1.5 |
| `pure` depth first, vr128 | 10,710 | −13.4% | 2,508 | 3,626 | 1,647 | 2,923 | 1.4 |
| `v2_vr128` | 9,958 | −19.5% | 2,352 | 3,333 | 1,550 | 2,717 | 1.5 |
| `learned_v2_vr128` | **9,269** | −25.0% | 2,220 | 3,092 | 1,517 | 2,434 | 4.0 |

The tiny family is 6 in every row except "no force1" (7).

- **Every bisection variant is worse than v2**, in every family.
- The pulse mostly returns the v2 incumbent. It improves 16 of 50 puzzles (`nbr` version) and ends 5% above P5 at
  the same 8 s.
- All 200 VR runs fitted exactly (exact last-use schedule, 0 Belady), so breadth-first live width is not a problem
  at 128 registers.

## 3. Scored puzzles (30)

| Policy | 48 registers | vr128 → 48 |
|---|---:|---:|
| v12 (current best, post-optimised) | 6,037 | |
| v2 | 8,368 | 6,637 |
| `learned_v2` | 7,638 | 6,182 |
| bisect `ends` | 8,381 | 6,738 |
| bisect `pure`, depth first | 8,980 | 6,934 |
| bisect `pure` | 9,182 | 7,360 |
| bisection pulse, 8 s | 8,309 | |

On practice and on scored puzzles, every bisection order is worse than the cheapest-next order at the same register
setting. The best variant (`ends`) is the one that is closest to v2.

## 4. Why it does not help (diagnostics on practice)

A target's *brackets* are the nearest already-built targets below and above it when it is built. In bisection these
are exactly the interval endpoints. The "reads lower/upper bracket" columns give the fraction of targets whose
instructions read that bracket.

| Policy | Reads lower bracket | Reads upper bracket | Reads any built target | Non-target instructions per target | Cost of largest target | Build position of largest target |
|---|---:|---:|---:|---:|---:|---:|
| v2 | 0.35 | 0.12 | 0.64 | 7.66 | 11.2 | 25.1 |
| bisect `pure` | **0.08** | **0.02** | 0.50 | 8.68 | 17.8 | 1 |
| bisect depth first | 0.24 | 0.14 | 0.57 | 8.39 | 17.8 | 1 |
| `ends` | 0.37 | 0.08 | 0.63 | 7.80 | 17.8 | 1 |
| `learned_v2_vr128` | 0.24 | 0.13 | 0.62 | 5.49 | 7.9 | 26 |

1. **Mid targets rarely reuse the endpoints.** Only 8% of builds read the lower endpoint and 2% the upper. There
   are two causes. Per-target log of `pure` on practice, 1,322 mid builds:

   | Registers | Lower endpoint held | Upper endpoint held | Lower endpoint read | Upper endpoint read |
   |---|---:|---:|---:|---:|
   | 48 | 0.31 | 0.33 | 0.07 | 0.02 |
   | 128 | 0.89 | 0.85 | 0.21 | 0.11 |

   - **(a) LRU eviction.** At 48 registers about two thirds of the endpoints have already been evicted when their
     midpoint is built. Breadth first separates a midpoint in time from its interval's endpoints, and this is why
     depth first does better.
   - **(b) Endpoints are numerically weak operands.** Even when they are held (at 128 registers), only 21% / 11%
     of mid builds read them.
     - At the top levels the endpoints are orders of magnitude apart: the median span of a puzzle is 4×10⁶ to
       3×10⁷, while the median adjacent ratio is 1.04 to 1.37.
     - `lo·q + r` is then just a generic radix step, which any held value offers equally well.
     - `hi − d` needs d ≤ t/2.
     - Explicit `hi − d` / `lo + d` plans ("anchors") were adopted wherever they were locally shorter, yet the total
       still rose by 36 instructions.
     - Exact division `hi / k` almost never applies.
     - Endpoints become near neighbours only at the deepest levels, where v2 gets them for free anyway: v2 picks the
       target that is currently cheapest, typically the one next to a held value.
2. **Building the largest target early costs about 6.6 instructions per puzzle** (17.8 against 11.2 when v2 builds
   it near the end, from the values it has accumulated by then). That explains about 23% of the +29 instructions
   per puzzle loss. `ends` pays only this cost and the first few steps (+1.7% overall).
3. **The order raises the number of helper instructions per target**: 8.68 against 7.66 non-target instructions
   per target (+13%).
   - Bisection forces targets in a fixed sequence, so most are built when nothing near them is held.
   - Cheapest-next is a greedy "nearest unbuilt target" tree that keeps each step short. Of the targets built by
     cheapest-next, 64% read an earlier target, against 50% for bisection.
4. **Virtual registers do not change the ranking.** `ends` at vr128 is +3.4% against v2 at vr128, and depth-first
   bisection at vr128 is +7.6%. More held values help every order alike; they do not make the brackets useful.

**Verdict.** The bisection order is not competitive, so it is not registered in `policies.py`. Its only useful
by-product: depth-first bisection is clearly better than breadth-first (13,404 against 13,822), because depth
first builds neighbours close together in time, so they are still held.

## 5. GRASP over target orders (30 scored puzzles, 30 s per puzzle)

**Construction.** Each round prices all remaining targets. The RCL is {c ≤ c_min + α(c_max − c_min)}; one target
is drawn uniformly from it and re-planned at full budget. Start 0 is deterministic. Two settings were run:
- the plain Planner (`v2`);
- `learned=True`: learned_v2's FastPlanner + cost model. At α = 0 this is learned_v2.

All constructions are planned with 128 virtual registers and squeezed into 48.

**Improvement and pool.** Each start gets `value_lns.improve` for 2 s. The elite pool holds 4 programs and is relinked
with `path_relinking.path_relink_pool` in the last 15% of the time; the remainder goes to LNS on the best program.

| Policy (30 s/puzzle; vr128 constructions) | Total | vs v12 | Puzzles better / worse than v12 |
|---|---:|---:|---:|
| v12 | 6,037 | – | – |
| `learned_v2_vr128` alone (no LNS) | 6,182 | +2.4% | |
| (ii) multi-start, no LNS, Planner, α = 0.2 | 6,354 | +5.3% | 4 / 25 |
| (ii) multi-start, no LNS, learned, α = 0.2 | 6,009 | −0.5% | 15 / 9 |
| (i) one deterministic v2 construction + 30 s LNS | 6,145 | +1.8% | 14 / 14 |
| GRASP, Planner, α = 0.2 | 6,098 | +1.0% | 12 / 15 |
| (i) deterministic `learned_v2_vr128` + 30 s LNS | 5,790 | −4.1% | 26 / 1 |
| GRASP, learned, α = 0.2 | 5,778 | −4.3% | 26 / 1 |
| **v12 + 30 s LNS** (`value_lns.improve` from v12, same budget) | **5,674** | **−6.0%** | 29 / 0 |
| per-puzzle best of v12 + LNS and GRASP | 5,643 | −6.5% | GRASP wins 10 of 30 |

**Effect of α.** First 15 of the 30 puzzles, learned constructor, 30 s per puzzle; v12 = 3,359 on these puzzles.

| α | Total | Mean randomized construction (sum) | Median starts per puzzle |
|---|---:|---:|---:|
| deterministic + LNS (control i) | **3,199** | 3,409 (α = 0) | 1 |
| 0.05 | 3,220 | 3,455 | 4 |
| 0.1 | 3,211 | 3,454 | 4 |
| 0.2 | 3,211 | 3,478 | 4 |
| 0.3 | 3,241 | 3,539 | 4 |

- Randomized constructions are 1.3–3.8% longer than the deterministic one, and the loss grows with α.
- At about 5 s per learned vr128 construction plus 2 s of LNS, only about 4 starts fit in 30 s.
- The diversity does not pay for the LNS time it takes away:
  - on 30 puzzles GRASP is −0.2% against (i), within noise;
  - on these 15 puzzles it is +0.4% to +1.3% worse at every α.
- Elite path relinking almost never improved the best program.

**GRASP verdict.**
- Almost all of the gain comes from the constructor (`learned_v2` with virtual registers) plus LNS. A one-start
  construction with LNS (control i) does as well as GRASP.
- With the plain Planner, GRASP (+1.0%) beats its own control (+1.8%), but both lose to v12.
- At an equal 30 s budget, LNS started from v12 beats GRASP by 1.8% (5,674 against 5,778). GRASP still wins
  10 of 30 puzzles, so it is a weak source of diversity, worth 31 instructions as a per-puzzle best.
- `grasp` is therefore **not registered**. For the time budget, run `learned_v2_vr128` and then
  `value_lns.improve` (or `scripts/improve.py`) on it. Reconsider GRASP only with a much cheaper constructor, when
  ≥ 20 starts fit in the budget.

Runs overshoot 30 s by up to about 5 s, because a running construction is not interrupted.

Raw per-puzzle JSONL and the run scripts are in the session scratchpad (`/tmp/claude-0/s/919499637705/scratchpad/`:
`fixed.jsonl`, `prac2.jsonl`, `scored.jsonl`, `grasp.jsonl`, `alpha.jsonl`). They are not durable.
