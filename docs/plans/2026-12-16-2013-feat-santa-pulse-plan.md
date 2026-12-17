---
title: "Santa 2026 | Multi-target Pulse search - Plan"
date: 2026-12-16
type: feat
topic: santa-pulse
artifact_contract: ce-unified-plan/v1
artifact_readiness: implementation-ready
product_contract_source: ce-brainstorm
execution: code
---

# Santa 2026 | Multi-target Pulse search - Plan

## Goal Capsule

**Objective.** Lower the total verified instruction count and certify how much room for improvement remains on individual puzzles. Report score and proof progress separately.

**Decision.** Enumerate arithmetic over a growing set of values. Contract every immediately reachable target in the unlimited-register model. Use that search both as a lower-bound oracle for fixed windows and as a source of shared recipes for the existing constructor. Keep a complete forward search as the proof mechanism. Selective reverse search can accelerate discovery.

**Authority and limits.** Follow the [calculator verifier](../../src/santa/verify.py) for feasibility and the [dev protocol](../../report/dev_subset.md) for comparisons. This refines the original brainstorming proposal against repository snapshot `5dba5a9`. It specifies experiments, without changing the solver. The implementer owns replay, measurements and the decision log. Stop on any unsound certificate. A negative result at the compute gate is a valid outcome. No Kaggle submission is part of this work.

---

## Product Contract

- R1. Keep the shortest verified program for each puzzle. Preserve historical coverage, all suffix inputs, the value limit, and physical register semantics. On failure retain the incumbent.
- R2. Label each result by scope and evidence. Separate a feasible witness, a certified lower bound, a proved optimum, and an interrupted or restricted search. A valid witness and an incomplete search may coexist.
- R3. Measure the incremental effects of enumeration, bounds, bidirectional completion, and shared helpers at matched compute. Report performance before and after taking portfolio minima.
- R4. Maintain independent exhaustive checks on small machines and relaxed instances. Every hard pruning rule must pass those checks. Approximate scores can order a complete search.

### What changes relative to the current solver

| Existing evidence | Decision |
|---|---|
| [v18](../../report/REPORT.md) totals 152,146 instructions. The [exactness study](../../report/exactness_analysis.md) reports a rigorous 29,818 lower bound. | Track verified upper and lower bounds per puzzle. The 80.4% gap relative to the incumbent measures uncertainty. It cannot predict savings. |
| [Value LNS](../../src/santa/value_lns.py) already cuts and regrows dependencies. [Bidirectional idea 5](../../report/bidirectional_pulse_analysis.md) already proposes windows. | Compare joint repair with existing LNS. Record a precise exit contract and the reasons a smaller budget was ruled out. |
| [Split beam](../../report/split_beam.md) builds balanced products and shares through the pool. The latest dev80 portfolio estimate is 151,394 after extra optimization versus 152,121 for its control on the same 12 changed puzzles. | Benchmark intentional shared-helper selection against split beam. The 727 difference is a weighted estimate on a selected experiment. It is neither a full run nor a matched cost for the initial portfolio search. |
| The aggregate difference between v18 and the mandatory target count is 152,146 − 26,898 = 125,248 writes. | A zero- or one-helper test is unlikely to settle most full puzzles at the root. Apply it near leaves and to small repairs. These excess writes may include repeated production. |

---

## Planning Contract

### 1. Three different claims of optimality

| Model | State and transitions | What can be proved |
|---|---|---|
| Physical puzzle | Ordered register file R including empty slots, and ever-hit mask C. One legal read-read-write instruction per arc. | Whole-puzzle optimum if all cheaper programs are excluded. |
| Unlimited-register relaxation | Distinct retained values A. A helper arc pays one unit, then closes reachable targets. | Lower bound on physical length. Equality with any verified physical program certifies that puzzle. |
| Fixed window | Actual entry registers, obligations inside the window and required exit slots. | Optimum conditional on the unchanged prefix and suffix contract. A different suffix or scheduling order may improve it. |

For each puzzle maintain certified L and verified U. An exact search need only exclude lengths below U. Sum bounds across independent puzzles. Full competition optimality requires closing every gap. A beam, a restricted recipe graph, and a time-limited search all need separate evidence to certify anything outside the explored subset.

### 2. Enumerated arithmetic and the helper graph

Let S be the starts, T the distinct targets, n = |T ∖ S|, and V the value limit. A recipe is a directed hyperarc (x,y,op) → z requiring both operands. The search node is the entire available set. A shortest path on numbers alone loses operand availability.

For an unordered pair x ≤ y, including x = y, emit legal results of x+y, x·y, y−x and y/x when exact. The reverse quotient can only be a positive integer for equal operands, already covered. Enforce 1 ≤ z ≤ V. Guard multiplication with x ≤ floor(V/y) and addition with x ≤ V−y before fixed-width evaluation. Keep operand order in the recipe. A pool of 48 distinct values has 1,176 unordered pairs and at most 4,704 candidates before filtering. A physical instruction search must additionally consider destination slots and overwrite effects.

Define F(A) as all legal one-step outputs outside A. Close A by repeatedly adding F(A) ∩ T until stable, recording witnesses in dependency order. A closed node branches on **every** h in F(A) ∖ T and advances to close(A ∪ {h}). Start at close(S). Stop once T ⊆ A.

**Claim.** If H* is the minimum number of helper arcs, the relaxed optimum is n + H*.

**Proof.** With unlimited retention, duplicate outputs can be removed and later uses redirected. Every remaining output is a first target appearance or a helper. Move every available target production earlier, skipping its later duplicate. This preserves all inputs and cannot increase the helper count. The sequence of remaining helpers is a path in the closed graph. Conversely, expand every closure in witness order. The resulting program pays exactly n target writes and one write per helper. Both directions preserve the value limit and exact division.

**Consequence.** Merge identical closed sets for relaxed distance. Their different witnesses can still have different register pressure. Retain alternate recipes for scheduling. If the number of initial occupied slots plus n + H* fits in the register file, appending to fresh slots suffices. Otherwise try [squeeze](../../src/santa/virtual_registers.py) and replay. One failed schedule leaves the physical gap open. Never force early target writes on the physical machine.

### 3. An oracle that tests joint feasibility

At closed A, build an inverted index from each candidate helper h to the targets attained by close(A ∪ {h}). Include cascading hits. For each missing t let W(t) be the helpers whose closure hits t.

- Zero extra helpers suffice exactly when closure already covers T.
- One extra helper suffices for a nonempty residual exactly when the intersection of every W(t) is nonempty. A complete empty intersection proves at least two. Retain a successful helper and its closure as a completion.
- For k helpers, recurse with budget k−1 on every child. Cache completed failures by puzzle, closed set and largest excluded budget. Keep a first-witness parent for feasible paths. Never record a timeout as a failure.
- If only part of the helper list was examined, a positive witness remains useful. Negative evidence is incomplete. At larger k a helper that hits **no** target immediately may unlock the best second helper. For example, with start 2 and sole target 16, the helper 4 hits no target as its own output but unlocks 16 immediately. For target 256 at limit 256, even closure after 4 misses it. The chain 4, 16, 256 is optimal since the largest reachable value can at most square on each step. Keep these branches in proof mode.

**Why joint reasoning matters.** With S = {2}, V = 10, T = {3,8}, the only first helpers are 1 and 4. The first unlocks 3, the second unlocks 8. Neither closure reaches both. Each target separately needs one helper, but their joint optimum needs two. A witness is 2/2 = 1, 2+1 = 3, 2+2 = 4, 4+4 = 8. Four instructions are optimal. With starts {2,3} and targets {10,12}, helper 5 instead unlocks both through 5+5 and 10+2. Summing independent helper costs would overestimate.

**Subset bounds.** For a subset P of demands change only the goal to P ⊆ A. Keep the full original T eligible for closure. With S = {2}, T = {4,8}, solving for 8 while treating 4 as a paid helper would falsely charge one. Combine exact subset helper bounds by maximum. Disjoint target groups can share intermediates.

**Further experiment.** For small k, build the complete depth-k helper frontier once. Store only maximal attained target masks for answering subset queries at that budget. A subset is attainable if contained in one mask. This compression is safe for answering completed queries. Two equal coverage masks can hide different helpers, so continue expansion from full closed states. Compare the index with repeated subset searches. Skip the index if only a single full-set query is needed.

### 4. Bounds for physical repair

Replay the prefix of a verified trace. For a window of length w, scan its suffix, processing reads before writes. Let E map every register read before its first suffix write to its original exit value, including pass-throughs. Let H contain targets absent from starts, prefix outputs and suffix outputs. Restoring E makes the fixed suffix deterministic. Members of H need only appear once.

At a forward label, let S be current values, M still-unhit members of H, and D = M ∪ (values(E) ∖ S). Use D as the target set for this local relaxation. Let Q be the mismatched required slots and Z their required values.

- Mandatory writes B = |Q| + |M ∖ Z|. Each mismatched slot needs a final write. Other missing historical values require separate writes.
- Let h be a lower bound on extra helpers for (S,D). Then **B + h** is safe. The counted mandatory writes produce values in S ∪ D, while each necessary relaxed helper lies outside S ∪ D. Projecting a physical continuation onto distinct new values yields a relaxed witness. Add only the helper component.
- Sort certified first-production distances for D as a₁ ≤ … ≤ aₙ. The i-th distinct first appearance cannot occur before aᵢ. At least n−i more writes follow. Take the maximum of aᵢ+n−i and B+h, using zero for the empty order bound.
- Prune if prefix length within the window plus this bound reaches the shortest valid window length. Initially seek at most w−1 instructions. An infeasible relaxed budget rules out the physical budget. A successful relaxed completion still needs a legal schedule.

Example with two mismatched slots both requiring 10, starts {2,3} and no other obligations. Two final writes and at least one helper are necessary. Taking only the maximum of slot count and relaxed length would give two. The combined bound gives three.

Use [BudgetTable](../../src/santa/p3_backward_budget.py) only at independently checked exhaustive levels. The [MITM oracle](../../src/santa/mitm_oracle.py) omits a diamond at F3. A hit supplies a candidate recipe. A miss from a truncated pool or grammar cannot prove distance four.

### 5. How the Pulse mechanisms fit together

| Research mechanism | Application and limit |
|---|---|
| [Lozano & Medaglia, 2013, §3](https://doi.org/10.1016/j.cor.2012.07.008) | Check legality, dominance and cheap bounds before expensive oracles. At identical physical registers and boundary, no greater cost and superset coverage dominates. Keep the dominating representative. |
| [Bolívar, Lozano & Medaglia, §§3.2–3.4](https://doi.org/10.1007/s11590-014-0742-x) | Try an incumbent tail, then a closure witness, then a greedy completion. Update U on replay. A completion closes the branch only when the bound excludes anything better. Pause after 2 or 4 arcs and resume by g + admissible remainder. Compare with uninterrupted DFS. |
| [Lozano, Duque & Medaglia, 2016, §4](https://doi.org/10.1287/trsc.2014.0582) | Reuse exhausted budgets, discard positive-cost cycles in complete states, and roll back redundant writes only if a retained shorter prefix dominates. Recomputing an evicted number is legal. |
| Cabrera, Medaglia, Lozano & Duque, *An exact bidirectional pulse algorithm for the constrained shortest path*, §§3.1–3.2, 6 | Use opposite queues and join physical labels by compatible slot obligations and historical hits. Selective backward search supplies completions. Retain exhaustive forward coverage for proof. |

A backward label (P,J,b) describes the slot requirements, prior hits and cost of a concrete suffix, initially (E,H,0). Prepend an instruction writing z to d. Reject a conflict with P[d], remove d, then unify the operand slots with their required input values. Reject conflicting bindings. Drop z from J and increment b. Removing the destination first permits overwriting a source.

Join a forward prefix when its registers satisfy P, its coverage contains J, and g+b improves U. Index by the rarest required slot/value or coverage bit. For near misses, try a bridge with budget U−1−g−b using the same window bound. Restrict inverse arithmetic to plausible operands for speed. Even a single subtraction can have an enormous number of predecessors. Missing a heuristic bridge proves nothing. A concrete backward label with fewer consistent bindings, fewer prior hits and no greater cost dominates a more restrictive one.

---

## Implementation Units

Each unit is separately measurable. Proposed paths below identify new modules. Existing solvers stay available as controls. Ship no default policy change on the strength of a toy result.

### U1. Arithmetic enumeration and independent references

**Covers R2, R4.** Add `src/santa/arithmetic.py` and `tests/test_arithmetic.py`. Expose legal results with witnesses, target closure and a simple rebuild operation. Start with Python integers. Compare the unordered generator against an independent ordered-pair interpreter. Test equal operands, exact and inexact division, bounds near 10¹⁸, and duplicate recipes.

For incremental enumeration, inherit parent results, remove newly held values from the candidate set, then pair each newly added value with the current pool including itself. Queue any target hits until stable. A child must never mutate its parent or siblings. In a physical cache, eviction invalidates witnesses, so rebuild initially. Optimize only after measuring rebuild cost. Compare complete result sets and replayable recipes after every update. Preserve multiple witnesses when scheduling matters.

**Exit.** Reproduce Appendix A and verify that rebuilding and incremental expansion agree. Record pair evaluations, unique results, cache bytes and elapsed time. Keep the simpler implementation if incremental maintenance loses.

### U2. Exact helper decision oracle

**Depends on U1. Covers R2, R4.** Add `src/santa/helper_pulse.py`. Accept starts, goals, free target set, limit, helper budget and deadline. Return feasibility with a witness, exhausted infeasibility, or unknown, plus the last fully proved lower bound. Explore smaller budgets first and retain transpositions under identical puzzle and goal semantics. Hashes need equality checks. Store parent recipes for each new value.

Test zero and one helper before deeper dives. For one helper, index direct hits by inverse operations, then propagate induced targets. When only direct hits are indexed, a missing direct hit for a particular target cannot rule out a cascade. Compare this with scanning all candidates. Order deeper branches by targets unlocked, estimated downstream cost and helper reuse. Include zero-hit branches in complete mode. Recheck bounds after queue resumption.

**Exit.** Match independent relaxed BFS on all Appendix A cases and force interruptions at multiple depths. A global proof may use a replayed program of length n+h and an exhausted budget h−1, or the mandatory count when h=0. Keep score and proof runs separately configurable.

### U3. Fixed-window repair and bidirectional completion

**Depends on U2. Covers R1–R4.** Add `src/santa/pulse_repair.py` and an opt-in method in `scripts/improve.py`. Extract E and H from a concrete trace. Start with windows of 6, 10 and 16 instructions centered on expensive residual chains, plus uniform controls. Recompute boundaries after an accepted edit. Preserve untouched prefix and suffix. Recheck the complete program with `check_program`.

Build tiny physical BFS before enabling pruning. Compare counts only, then helper and order bounds, then queues, direct joins, and bridges. Test raw instruction expansion on 2–4 registers. On real instances try the relaxed witness first, then targeted physical repair with strict time caps. Declare a window proved only after a matching bound or exhaustive physical exclusion.

**Exit.** Log window length, mandatory writes, available helper budget, cuts by rule, elapsed time, queue peak, first improvement, certified windows and failed allocations. If most candidates are blocked by the fixed exit map, test rescheduling two connected dependency cones as a separate heuristic neighborhood.

### U4. Shared-helper construction

**Depends on U1, independent of U3. Covers R1, R3.** Add an opt-in variant of `split_beam.construct` and register it in `src/santa/policies.py`. Use the arithmetic index to identify helpers shared by two to four expensive targets. Also propose multi-step helpers near t/x from balanced splits t = x·h ± r. Include the full cost of constructing h. These additional proposals are heuristic.

Invert proposals by helper. Rank by estimated union cost saved versus the same targets from the same pool. Count shared definitions once on both sides, include residuals, reject cycles, retain the original beam branch, and finish the entire puzzle. Compare virtual DAG size, allocated length and post-LNS length. A helper that reduces isolated target costs may lose after allocation.

**Exit.** Require incremental verified savings against the existing split-beam portfolio at matched total CPU. If gains disappear on allocation, examine live ranges before widening the beam. If they disappear only after LNS, compare lineage diversity and portfolio wins.

### U5. Evidence and compute allocation

**Depends on the unit under comparison. Covers R1–R4.** Record method, seed, puzzle ID, scope, input fingerprint, upper and lower bounds, proof reason, exhausted budget, restricted branches, timeouts and verified output length. For any certificate retain reproducible configuration and an auditable reason for every excluded region. Rerun exact decisions with deterministic ordering. Search logs alone are not independently checkable proofs.

Start with U1 and U2 on tiny inputs. Sample real windows to measure the distribution of remaining helper budgets. Favor U3 if many windows reach 0–1 slack and closures are inexpensive. Otherwise prioritize U4 and keep U3 as a correctness benchmark. Defer larger subset tables and parallel frontiers until profiling justifies them.

---

## Verification Contract

- V1. Run `python -m unittest discover -s tests -p 'test_*.py'` for the proposed standard-library tests. Validate every returned instruction sequence independently. Include initial target hits, a hit immediately overwritten, duplicate required slots, pass-through slots, suffix-only hits, self-operations, a diamond and a helper with no immediate target. Verify that deleting a branch or forcing a deadline cannot produce a false proof.
- V2. Compare each hard lower bound with the true remaining length at every reachable state of small physical fixtures. Include a case that requires preserving a value after its target was hit. Disable any violating rule. Cross-check complete forward search with and without reverse completions.
- V3. With local competition data and the v18 incumbent, screen on dev30. Use the same IDs, seeds, workers, warm-up and CPU budget for all arms. Start with a proposed 2 seconds per puzzle per arm. Progress to 30 seconds only for promising methods. Compare v18 + LNS, v18 + repair and an equal-time hybrid. For constructors charge all settings and compare before and after identical LNS.
- V4. On the 85 weighted dev80 puzzles use `python scripts/eval_dev.py submissions/dev_NAME.csv`. Report paired wins/ties/losses, weighted total, per-class change, verified instructions saved per CPU second, proof counts, invalid results and missing rows. The evaluator falls back to baseline. Report those failures independently. Treat shifts below roughly 0.5% cautiously. Confirm convincing results on fresh puzzles or the full set before claiming a competition gain.

---

## Definition of Done

The reference enumerator, relaxed search and any enabled repair or constructor pass their applicable checks. Every accepted candidate replays. Report which claims are local, relaxed or global, and list unresolved cases. Append measurements and a keep, revise or stop decision to [the evaluation log](../../report/dev_subset.md). A method that loses its matched comparison remains disabled. No result requires a full competition run merely to finish a negative experiment.

---

## Appendix A. Reproducible enumeration check

A small experiment for this proposal compared ordinary relaxed BFS with closed-state BFS through **all** necessary helper depths. Both searches retain every value. Each builds the full next layer before checking for success. This deliberately simple reference shares the arithmetic generator, so U1 still needs an independent arithmetic check.

For limit 10, every one- or two-element starting set and every disjoint one- to three-element target set gave **5,430 agreements**. Minimum helper counts were 0 on 1,962 cases, 1 on 2,730, 2 on 715 and 3 on 23. Summing distinct states discovered separately per puzzle gave **274,479 ordinary versus 17,711 closed**. Closure adds work per state. This measures state count, without estimating production runtime, register feasibility or Kaggle improvement.

```python
from itertools import combinations, product
from functools import cache
from collections import Counter

@cache
def moves(A):
    return frozenset(z for x, y in product(A, repeat=2)
                     for z in (x+y, x-y, x*y, x//y if x%y == 0 else 0)
                     if 1 <= z <= 10) - A

def search(S, T, contract):
    def close(A):
        if contract:
            while (hits := moves(A) & T):
                A = A | hits
        return A
    level = {close(S)}
    seen = set(level)
    depth = 0
    while level:
        if any(T <= A for A in level):
            return depth, len(seen)
        level = {close(A | {z}) for A in level for z in moves(A)} - seen
        seen.update(level)
        depth += 1
    return None, len(seen)

counts = Counter()
raw = closed = 0
V = frozenset(range(1, 11))
for k, m in product((1, 2), (1, 2, 3)):
    for s in combinations(V, k):
        S = frozenset(s)
        for t in combinations(V - S, m):
            T = frozenset(t)
            d, a = search(S, T, False)
            h, b = search(S, T, True)
            assert d == (None if h is None else m+h)
            counts[h] += 1
            raw += a
            closed += b
print(sum(counts.values()), counts, raw, closed)
```
