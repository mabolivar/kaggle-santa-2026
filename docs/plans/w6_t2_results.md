# Wave 6 T2: offline expert computational scaling — results

Lane T2, dispatch key `santa-pr1-teacher-cost-v1`, branch `wave6/teacher-cost`.
- Directive: comment 7827206824 (`docs/plans/wave6/owner-comment-7827206824.md`).
- Freeze commit: `0e8c296c9b7424eecd22c8309a413ed92976c270`, made before any completion or proof outcome on the nine dev IDs.
- Manifest: `docs/plans/w6_t2_manifest.json`.
- Machine-readable summary: `docs/plans/w6_t2/summary.json`, produced by `scripts/w6_t2_report.py` with frozen rules.

**Verdict: the rule fails. Prioritise physical rollouts over more conditional certificates.** Coverage is complete: no missing rows, no errors and no soundness flags. No scale-up, no 600-s tier, no fitting.

## Scope (frozen)
- **States:** 18, the root and the unchanged-builder successor of each of the nine fit-development IDs. These are **builder snapshots for calibration, not student-visited DAgger evidence**.
- **Pair at each state:** the baseline (`builder_step`) against the first legal nonbaseline option of the Wave 5 menu (GroupGenerator, menu_max 8). Options are ordered by ascending sha256 of canonical ordered writes plus sorted covers.

| status | pairs | detail |
|---|---|---|
| supported (group 2–3 targets) | 12 | 8 parents |
| unsupported (group > 4) | 4 | 0158:root (8), 0111:succ (6), 0060:root (8), 0012:succ (8). No query; kept in the denominators; physical rows still produced |
| excluded | 2 | 0046 root and successor: the menu holds only the baseline (no legal nonbaseline option). Kept in the denominators |

Why some union groups exceed 4. The alternatives are mostly prefix or interleave joints with empty `covers`. Their declared outstanding targets are the generator's `meta.group`, which `w5_teacher._plan_group` reads, as the frozen rule says. The four unsupported pairs pick a `recipe_joint` alternative whose declared group lists every target with a price drop (6 or 8 targets). This is broader than the "2–4" group size in the Wave 5 manifest. Without `meta.group`, most alternatives would declare nothing, and the group would collapse to the baseline's own target. Per-source counts for all 16 pairs:
- 14 of 16 alternatives get their targets only from `meta.group`.
- 0094:succ and 0007:root also cover or produce a target.

There were no per-option illegality exclusions. Menus, actions and exclusions are in `docs/plans/w6_t2/pairs.json`.

**Charged cost.**
- C(a) = k_a + |G missing at s'_a| + H_G(s'_a), for the identical union group G.
- One fresh pinned process per (pair, action, tier), with no cache or warm start.
- KMAX = 12 and the node cap is non-binding, so only the deadline differs between tiers.
- Separation requires exact different values or strictly disjoint intervals. The smaller upper bound is never a winner.

## Proof outcome per pair and tier (charged cost intervals, base vs alt)

| pair | 2 s | 10 s | 30 s | 120 s | margin (lower bound) |
|---|---|---|---|---|---|
| 0075:root | [17,∞) vs [10,∞) unres. | unres. | unres. | unres. | – |
| 0075:succ | unres. | unres. | unres. | unres. | – |
| 0158:succ | unres. | unres. | unres. | unres. | – |
| 0111:root | unres. | unres. | unres. | unres. | – |
| 0094:root | 11 vs [11,∞) unres. | 11 vs [11,∞) unres. | **base** 11 vs [12,∞) | **base** | 1 |
| 0094:succ | **base** 9 vs [10,∞) | **base** | **base** | **base** 9 vs 11 (exact) | 1 at 2 s, then 2 |
| 0059:root | 12 vs [12,∞) unres. | unres. | **base** 12 vs [13,∞) | **base** | 1 |
| 0059:succ | unres. | unres. | unres. | unres. | – |
| 0007:root | **base** 8 vs 10 (exact) | base | base | base | 2 |
| 0007:succ | **base** 6 vs 8 (exact) | base | base | base | 2 |
| 0060:succ | unres. | unres. | unres. | unres. | – |
| 0012:root | unres. | unres. | unres. | unres. | – |

- **Every certified winner is the baseline.** No tier certified the alternative on any pair.
- **Intervals for the expensive actions never closed.** Most unresolved pairs have an alternative with a much lower lower bound (for example 0012:root, base [21,∞) vs alt [14,∞)). They remain unresolved, as the rule requires.
- **Query status by tier.** Unknown (interrupted at the deadline): 18, 17, 17 and 16 of 24 at 2, 10, 30 and 120 s.
- **Clean runs.** There were no node-cap stops and no CPU/wall mismatches above 10%.

## Physical reference (empirical, never proof)
Each branch was completed with a fresh builder Completion (K=128), then finish, then check_program, then LNS for 10 CPU-s at seeds 0–2. d = L(base) − L(alt); positive means the alternative is shorter.

| pair | status | d pre-LNS | d post-LNS (mean) | dropped plan writes (alt) |
|---|---|---|---|---|
| 0075:root | sup | 0 | −0.67 | 0 |
| 0075:succ | sup | −2 | −0.33 | 1 |
| 0158:root | unsup | +6 | +5.00 | 0 |
| 0158:succ | sup | −2 | −4.33 | 0 |
| 0111:root | sup | −1 | +4.33 | 0 |
| 0111:succ | unsup | +1 | +1.33 | 0 |
| 0094:root | sup | −4 | −2.00 | 0 |
| 0094:succ | sup | 0 | +5.33 | 0 |
| 0059:root | sup | 0 | 0.00 | 0 |
| 0059:succ | sup | 0 | +12.33 | 0 |
| 0007:root | sup | −5 | 0.00 | 0 |
| 0007:succ | sup | −5 | −0.33 | 0 |
| 0060:root | unsup | +5 | +1.33 | 0 |
| 0060:succ | sup | +5 | +2.33 | 1 |
| 0012:root | sup | +6 | +1.67 | 0 |
| 0012:succ | unsup | +1 | −2.00 | 0 |

- **Baseline reproduction.** Every baseline branch reproduces the Wave 5 incumbent length and program_sha.
- **Repeated labels.** Root and successor share one baseline program per parent, giving 8 repeated program shas. Root and successor pairs on one parent are not independent.
- **Signs across all 16 physically labelled pairs.**
  - Pre-LNS: alternative shorter 6, baseline shorter 6, ties 4.
  - Post-LNS mean: alternative shorter 8, baseline shorter 6, ties 2.
- **Dropped writes.** Two alternative branches each dropped one committed plan write (0075:succ and 0060:succ). Baseline branches dropped none.
- **LNS.** Per-seed CPU was 9.91–10.01 s, with no CPU/wall mismatch.

## Decision table
- **Policy:** the strict certified winner, else baseline.
- **Separated:** strict winners only.
- **Net savings:** summed over all 18 pairs.
- **Labels/CPU-h:** separated pairs divided by that tier's own proof CPU.

| tier | separated (parents) | new vs 2 s | agree / tie / reversal, pre-LNS | agree / tie / reversal, post-LNS | net savings pre / post | proof CPU-s (per supported pair) | labels/CPU-h | strict post-LNS agreements/CPU-h |
|---|---|---|---|---|---|---|---|---|
| 2 s | 3 (2) | – | 2 / 1 / 0 | 1 / 1 / 1 | 0 / 0 | 37.3 (3.1) | 289.6 | 96.5 |
| 10 s | 3 (2) | 0 | 2 / 1 / 0 | 1 / 1 / 1 | 0 / 0 | 179.9 (15.0) | 60.0 | 20.0 |
| 30 s | 5 (3) | 2 (0094:root, 0059:root; 2 parents) | 3 / 2 / 0 | 2 / 2 / 1 | 0 / 0 | 519.1 (43.3) | 34.7 | 13.9 |
| 120 s | 5 (3) | 2 (same pairs; nothing beyond 30 s) | 3 / 2 / 0 | 2 / 2 / 1 | 0 / 0 | 1,966.3 (163.9) | 9.2 | 3.7 |

**Gate on the extra-time policy** (strict winner from any tier above 2 s, which here equals the 30-s and 120-s outcomes):
1. At least 4 newly separated pairs across at least 3 parents: **fails**. There are 2 new pairs on 2 parents.
2. At least 75% of new pairs agree strictly post-LNS: **fails**. Only 1 of 2 does (0094:root agrees; 0059:root is a physical tie).
3. Net post-LNS savings over the 2-s policy are positive after removing the best parent: **fails**. Savings are 0 with or without the best parent, because every certified winner is the baseline, so choosing the winner never departs from the baseline.

The one 2-s reversal is 0094:succ. Certified base wins by 1–2 charged writes, but post-LNS the alternative is 5.3 shorter on mean, with pre-LNS d = 0.

**Cost against direct rollout supervision (measured).**

| | CPU-s per pair | pairs labelled | labels/CPU-h |
|---|---|---|---|
| Physical finish, both branches (completion + allocator + check_program) | 15.3 | 16/16 (12 strict pre-LNS signs) | about 235 (all 16 pairs) |
| Physical with matched LNS (3 seeds × 10 s × 2 branches) | 75.8 | 16/16 (14 strict post-LNS signs) | about 47 |
| Proof at 2 s / 10 s / 30 s / 120 s | 3.1 / 15.0 / 43.3 / 163.9 | 3 / 3 / 5 / 5 of 12 supported (all baseline) | 290 / 60 / 35 / 9 |

Proof labels exist only for supported pairs (12 of 18) and only conditionally on the group. Rollouts labelled every pair that has an option, including the 4 unsupported ones, and found the alternative shorter in 6 pairs pre-LNS and 8 post-LNS. No certificate ever pointed to the alternative.

## Caveats
- **Small and correlated sample.** There are 18 builder snapshots and 8 supported parents. The two pairs per parent share a baseline program. This is calibration, not student-visited evidence.
- **Proofs are conditional.** They are relaxed-group costs, conditional on the union group. They are not whole-program bounds and were kept out of any full-program training set. No fitting was done.
- **Structural bias.** The certified winners all being the baseline partly reflects charging k committed writes against a successor that is otherwise unbounded (hi = ∞). A cheap-looking alternative can only win if its own witness closes, and none did at these tiers.
- **Single draw.** Post-LNS means use three seeds of a stochastic search. A post-LNS d of up to about ±2 is within the observed seed spread.
- **Not run.** The 600-s tier is left for a separate decision, per the directive.

## Validation
- **Frozen fixtures** (`tests/test_w6_t2.py`, 34 passed before the freeze):
  - brute-force BFS oracle on tiny synthetic states;
  - exact values match;
  - lo ≤ true ≤ hi under node truncation and a 0-s deadline;
  - separation sign and symmetry;
  - an unbounded side never wins.
  - Caveat: in those fixtures, open intervals arose only with the trivial lo = 0.
- **Post-freeze additive test** (`tests/test_w6_t2_postfreeze.py`, not in the frozen hashes, 2 passed). It sweeps max_nodes over 2–29, producing 107 open intervals [lo, ∞) with lo = 1–3. All contain the brute-force truth. Four separations involving an open interval all have the correct sign. This covers the interval form behind the two newly separated pairs.
- **Real rows:** cross-tier intervals of every action intersect, and no winners conflict.

## Budget (process CPU, `docs/plans/w6_t2/ledger.jsonl`)

| item | CPU-s |
|---|---|
| tests, fixture checks, profiling (non-dev 0058), pipeline smoke test (non-dev 0058/0106) | 160.9 |
| freeze (pairs build; the line is double-counted by wrapper and script, conservative) | 40.0 |
| proof 2 / 10 / 30 / 120 s | 37.3 / 179.9 / 519.1 / 1,966.3 (total 2,702.6 of a 3,888 maximum) |
| physical (32 branches: completion + finish + LNS) | 1,213.4 |
| drivers, reporting | about 1 |
| **total** | **4,121.7 of 10,800** (ledger sum; summary.json shows 4,117.3 because it predates the last lines) |

There were no transfers, extensions or reruns, and no job errors.
