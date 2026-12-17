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

## Agent handoff

Give each agent the repository at the agreed integration commit, this document and a single unit ID. Each unit below is a separate change. Read the shared contract, your unit, its fixtures and the verification gates. Use a separate branch, work only in owned files, run the smallest relevant tests first and return the report below. Do not submit to Kaggle, commit competition data, change default solvers, or start another unit. If a dependency is absent, identify the missing commit or interface. Avoid inventing a private replacement.

### Execution order and ownership

All paths in the module column are under `src/santa/` unless a full repo path is given. Every unit also owns `tests/test_pulse_uN.py` with N replaced by its number. Use standard-library unittest discovery without modifying shared test setup.

| Unit | Owner's files | Start after | Deliverable |
|---|---|---|---|
| U1 | `arithmetic.py`, `pulse_types.py`, `tests/pulse_reference.py` | Immediately | Shared types, exact generator, relaxed BFS and fixtures |
| U5a | `scripts/bench_pulse.py`, `tests/test_pulse_u5.py` | Immediately | Dataset preflight, baseline adapter and result format. Use synthetic rows until U1 lands. |
| U2 | `helper_pulse.py` | U1 | Budget decision and closure witnesses |
| U4 | `shared_helpers.py`, `split_beam.py`, `policies.py` | U1 | Opt-in constructor variant |
| U6 | `arithmetic_dag.py`, `requirements-pulse-dag.txt` at repo root | U1 | Optional finite-DAG optimization experiment |
| U3 | `pulse_repair.py`, `scripts/improve.py` | U2 | Physical reference and repair adapter |
| U7 | `pulse_bounds.py` | U2 | Subset and relaxed reachability bounds |
| U8 | `pulse_parallel.py` | U2, U5a and serial profiling gate | Bounded parallel search |
| U5b | U5a files and `report/dev_subset.md` | Each applicable unit | Integrate its adapter, evaluate, record outcomes |

U5a and U5b belong to one owner. U1 freezes data types before dependent work. U2 owns an optional bound callback and a root-child entry point so U7 and U8 need no competing edits. U5b connects these hooks in the benchmark driver. Only U5 edits the evaluation log. Integration order is U1 plus U5a, then U2/U4/U6, then U3/U7 and optionally U8. Run the suite after each merge. Keep unpromoted methods behind opt-in flags. Revert a failing adapter independently.

### Shared interfaces

These are proposed Python interfaces. Use the existing [Puzzle, Instruction and Program](../../src/santa/io.py) unchanged. An Instruction is (operator, left register, right register, destination register). A Recipe uses **values**, with named fields op, left, right, result. A Recipe sequence is never a submission.

- `Values = frozenset[int]`. `Query(starts, free, goals, limit)` uses Values and requires goals ⊆ free. All values are positive and at most limit. Whole puzzle queries use all targets for free and goals. Subset queries restrict only goals. For repairs use D for both.
- `Limits(deadline, max_nodes, max_bytes, seed, mode)` uses an absolute monotonic deadline, local node allowance, memory allowance, deterministic integer seed and mode exact or heuristic. Pass the remaining budget down calls. Check before expensive builds and at least every 256 expansions. The parent enforces a process limit for noninterruptible calls.
- `Decision(status, scope, k, helper_lb, recipes, exhausted, reason, stats)`. Status is feasible, infeasible or unknown for the query at budget k. Scope is relaxed, restricted_dag, restricted_child or physical_window. For restricted_child include the first helper and report bounds only for that restriction. Here k counts helpers for value models and instructions for physical windows. Use null for inapplicable helper bounds. A positive answer requires a replayable witness, including an empty sequence when already solved. A negative answer needs complete exclusion within its named scope. Unknown preserves earlier certified bounds. Exhausted records the largest contiguous failed budget starting at zero, initially −1. Never infer it from an incumbent.
- `Candidate(program, origin, stats)` carries an optional physical Program. Keep physical witnesses here, leaving Decision.recipes empty for physical queries. U3 returns both objects for the requested window. Record offsets and replacement length in stats. Global acceptance always uses the full program. Stats are JSON-compatible counters. Exceptions or no candidate must be visible even when the prior program is retained.
- U1 exposes `enumerate_recipes(A, limit)`, `extend(index, added)` and `close(A, free, limit) -> (Values, tuple[Recipe, ...])`. Index entries map each new result to witness alternatives. Return stable order by result, operator and operands. Close uses the full enumerator. A partial index can suggest candidates but cannot certify absence.
- U2 exposes `decide(query, k, limits, *, bound=None, first_helper=None) -> Decision`. The callback `bound(query, closed, remaining, limits) -> int` returns a certified additional helper count, default zero. A fixed first helper restricts the answer to that child and counts against k. A failed restricted decision cannot raise the unrestricted lower bound. Include the restriction in the reason and cache identity. Only U8 can aggregate child failures into a parent failure.
- U3 exposes `repair(puzzle, program, lo, hi, limits) -> (Candidate, Decision)` with half-open offsets. U4 exposes `construct_shared(puzzle, limits) -> Candidate`. U6 and U8 expose `decide_dag(query, k, limits)` and `decide_parallel(query, k, limits, workers)` returning Decision. U7 implements the callback. U5 imports optional modules lazily so absent experiments do not break baseline runs.

### Common reporting and budget rules

Each owner returns the base and head commit, files changed, commands and pass/fail/skip counts, fixture disagreements, cost and memory, unsupported cases, and one recommendation with evidence. Include raw run IDs, not private data. Benchmarks and logs stay outside version control except aggregate results in the evaluation log. For math-only units report proof coverage and elapsed time even if no physical candidate is produced.

The following are initial experimental ceilings, chosen to limit cost. They are adjustable parameters. Do not silently increase them to obtain a result.

| Stage | Per puzzle and arm | Memory and workers | Escalation |
|---|---|---|---|
| Synthetic correctness | 60 s per unit suite initially, 100,000 states per individual decision | 512 MiB per process, one worker | Split fixtures if necessary. Any incomplete reference is a skipped check. |
| dev30 screen | 2 CPU seconds, one million expansions, 5 s wall watchdog | 1 GiB total, one worker | Promote only reproducible verified wins or more proved cases at matched time. |
| dev80 confirmation | 30 CPU seconds, 10 million expansions, 45 s watchdog | 2 GiB total, one worker except U8 | Run only promoted comparisons. Confirm promising results on untouched data. |
| U8 pilot | Same total CPU and node budget as serial | Two workers sharing the total memory allowance | Count child and coordinator CPU. Disable nested BLAS, Numba and solver threading. |

Use a separate fixed warm-up fixture for all arms and record cold-start cost. Include preprocessing, failed configurations, replay and scheduling in the charged puzzle budget. Enforce the lower of time, nodes and memory. Record external kills as unknown, discard unverified partial results and keep the parent-owned incumbent. Never present a skipped or capped run as exhaustive. The 37-row dev30 set and 85-row dev80 set are screens, not independent validation sets.

---

## Implementation Units

Each unit is separately measurable. Proposed paths below identify new modules. Existing solvers stay available as controls. Ship no default policy change on the strength of a toy result.

### U1. Arithmetic enumeration and independent references

**Covers R2, R4.** Add `src/santa/arithmetic.py` and `tests/test_arithmetic.py`. Expose legal results with witnesses, target closure and a simple rebuild operation. Start with Python integers. Compare the unordered generator against an independent ordered-pair interpreter. Test equal operands, exact and inexact division, bounds near 10¹⁸, and duplicate recipes.

For incremental enumeration, inherit parent results, remove newly held values from the candidate set, then pair each newly added value with the current pool including itself. Queue any target hits until stable. A child must never mutate its parent or siblings. In a physical cache, eviction invalidates witnesses, so rebuild initially. Optimize only after measuring rebuild cost. Compare complete result sets and replayable recipes after every update. Preserve multiple witnesses when scheduling matters.

**Exit.** Reproduce Appendix A and verify that rebuilding and incremental expansion agree. Record pair evaluations, unique results, cache bytes and elapsed time. Keep the simpler implementation if incremental maintenance loses.

### U2. Exact helper decision oracle

**Depends on U1. Covers R2, R4.** Add `src/santa/helper_pulse.py`. Use Query and Limits from U1. Return feasibility with a witness, exhausted infeasibility, or unknown, plus the last fully proved lower bound. Explore smaller budgets first and retain transpositions under identical puzzle and goal semantics. Hashes need equality checks. Store parent recipes for each new value.

Test zero and one helper before deeper dives. For one helper, index direct hits by inverse operations, then propagate induced targets. When only direct hits are indexed, a missing direct hit for a particular target cannot rule out a cascade. Compare this with scanning all candidates. Order deeper branches by targets unlocked, estimated downstream cost and helper reuse. Include zero-hit branches in complete mode. Recheck bounds after queue resumption.

**Exit.** Match independent relaxed BFS on all Appendix A cases and force interruptions at multiple depths. A global proof may use a replayed program of length n+h and an exhausted budget h−1, or the mandatory count when h=0. Keep score and proof runs separately configurable.

### U3. Fixed-window repair and bidirectional completion

**Depends on U2. Covers R1–R4.** Add `src/santa/pulse_repair.py` and an opt-in method in `scripts/improve.py`. Extract E and H from a concrete trace. Start with windows of 6, 10 and 16 instructions centered on expensive residual chains, plus uniform controls. Recompute boundaries after an accepted edit. Preserve untouched prefix and suffix. Recheck the complete program with `check_program`.

Build tiny physical BFS before enabling pruning. Compare counts only, then helper and order bounds, then queues, direct joins, and bridges. Test raw instruction expansion on 2–4 registers. On real instances try the relaxed witness first, then targeted physical repair with strict time caps. Declare a window proved only after a matching bound or exhaustive physical exclusion.

**Integration.** Extend `--method` with `pulse` and `pulse_hybrid` without changing the default `both`. Pass `--time` as a single shared limit. For the hybrid, run LNS first, then repair the best verified trace. Reuse the existing input pool, IDs and output validation.

**Exit.** Log window length, mandatory writes, available helper budget, cuts by rule, elapsed time, queue peak, first improvement, certified windows and failed allocations. If most candidates are blocked by the fixed exit map, test rescheduling two connected dependency cones as a separate heuristic neighborhood.

### U4. Shared-helper construction

**Depends on U1, independent of U3. Covers R1, R3.** Add an opt-in variant of `split_beam.construct` and provide a separate opt-in registry in `src/santa/policies.py`. Use the arithmetic index to identify helpers shared by two to four expensive targets. Also propose multi-step helpers near t/x from balanced splits t = x·h ± r. Include the full cost of constructing h. These additional proposals are heuristic.

Invert proposals by helper. Rank by estimated union cost saved versus the same targets from the same pool. Count shared definitions once on both sides, include residuals, reject cycles, retain the original beam branch, and finish the entire puzzle. Compare virtual DAG size, allocated length and post-LNS length. A helper that reduces isolated target costs may lose after allocation.

**Integration.** Preserve the existing return type of `split_beam.construct`, which is a Pool. Add a disabled-by-default option and keep the current `solve` path intact. Use `squeeze(puzzle, pool.defs, pool.pos, info)` before packaging the opt-in physical Candidate. Adapt the registered policy to the existing Puzzle → Program contract and keep experimental entries out of the default run.

**Exit.** Require incremental verified savings against the existing split-beam portfolio at matched total CPU. If gains disappear on allocation, examine live ranges before widening the beam. If they disappear only after LNS, compare lineage diversity and portfolio wins.

### U5. Evidence and compute allocation

**U5a starts independently. U5b depends on the unit under comparison. Covers R1–R4.** Record method, seed, puzzle ID, scope, input fingerprint, upper and lower bounds, proof reason, exhausted budget, restricted branches, timeouts and verified output length. For any certificate retain reproducible configuration and an auditable reason for every excluded region. Rerun exact decisions with deterministic ordering. Search logs alone are not independently checkable proofs.

Start with U1 and U2 on tiny inputs. Sample real windows to measure the distribution of remaining helper budgets. Favor U3 if many windows reach 0–1 slack and closures are inexpensive. Otherwise prioritize U4 and keep U3 as a correctness benchmark. Defer larger subset tables and parallel frontiers until profiling justifies them.

**U5a driver contract.** Use Python 3.10+ with the [repo dependencies](../../README.md). Read the chosen subset by ID and validate unique positive weights, puzzle coverage and the baseline with `check_program` before running. Use `data/puzzles.csv` and `submissions/v18.csv` locally. If either is absent, finish the synthetic checks, name the missing path and skip scored claims. Do not fetch competition credentials. The proposed driver accepts `--set`, `--base`, `--arms`, `--seconds`, `--workers`, `--seed` and `--out-dir`. Each arm gets a fresh puzzle state. Use `santa.io.write_submission` for selected IDs and a separate JSONL stream for raw outcomes.

Each row includes run ID, git SHA, config digest, puzzle fingerprint, ID, seed, subset, arm, scope, budget unit, budget, status, reason, restriction flags, exhausted budget, certified bound, raw length, retained length, fallback reason, node and pair counts, CPU seconds, wall seconds and peak bytes. Use null for missing observations. Exclude unknown candidates from raw paired lengths and report the denominator. For the portfolio use the verified baseline on failed rows. Compute weighted savings as sum of weight × (control length − arm length). Count unweighted wins, ties and losses on the same IDs. Keep proof scope and helper units separate from physical lengths.

**U5b comparison matrix.** Freeze IDs, seed 1, worker count, pool size and build before any comparison. Change one factor per row. Use seeds 2 and 3 to check unstable gains before escalation.

| Owner | Control → variant | Primary outcome |
|---|---|---|
| U1 | Rebuild → incremental pair index | Pair evaluations and elapsed time at identical successor sets |
| U2 | Ordinary BFS → closure BFS, then DFS → pause depths 2 and 4 with identical arcs | States, time to decision, exhausted budgets |
| U3 | Existing LNS → repair → half-time LNS plus half-time repair. Within repair add completion, then joins, then bridges | Marginal verified savings and window proof count |
| U4 | Same split beam → joint helper score → private rollouts, with and without equal LNS time | Raw and post-allocation wins, savings after LNS |
| U6 | U2 → complete DAG on small queries. Restricted DAG versus existing regrow separately | Proved decisions per second or replayed gains by scope |
| U7 | No extra bound → layers → subsets → both | CPU saved net of callback cost |
| U8 | Serial → static partition → dynamic queue | Total CPU, wall latency, definitive answers and overhead |

**Example commands after implementation** from the repo root. The first driver comparison exercises the fallback and baseline paths. Add new arms only when their modules exist.

```bash
export PYTHONPATH=src
python -m unittest discover -s tests -p 'test_pulse_*.py'
python scripts/bench_pulse.py --set subsets/dev30.csv --base submissions/v18.csv \
  --arms baseline lns --seconds 2 --workers 1 --seed 1 --out-dir submissions/pulse-screen
python scripts/eval_dev.py --set subsets/dev30.csv --base submissions/v18.csv \
  submissions/pulse-screen/lns.csv
```

For the hybrid charge 50% to each stage, including construction and cleanup. If warm-up or baseline preflight fails, mark the comparison blocked. Do not compare completed arms against missing controls. Record whether full-data comparisons remain pending.

### U6. Optimize an enumerated arithmetic DAG

**Depends on U1. Covers R1, R2, R4.** Test whether jointly choosing definitions beats greedy assembly for several outputs. Start with a small optional OR-Tools CP-SAT model. Isolate the dependency in the root optional requirements file, record the tested version, run one solver thread, and skip cleanly when absent. The normal solver must remain importable.

**Model.** Let W contain starts and candidate values. Index all retained recipes by output. Fix starts active at rank zero and all goals active. For every other value v use a binary active flag x[v], an integer rank in 1 through |W|, and one binary y[e] per producing recipe. Enforce sum of incoming y = x[v]. Each selected recipe implies both inputs active and output rank strictly above each input. A repeated input is allowed. A non-start with no producer cannot activate. An absent goal means this graph has no witness. Limit the sum of active non-start values outside free to k. Use integer indices for values and prevalidate arithmetic outside the model. Optional minimization of this same sum gives the minimum within W. Expand selected recipes by rank and re-evaluate every output independently.

**Two modes with different evidence.**

1. Restricted mode builds W from incumbent definitions and top alternatives for two to four goals. All-legal-pair regeneration inside W can find cheaper definitions. A failed restricted solve only excludes this graph. A feasible witness can improve the global upper bound after allocation and replay.
2. Complete envelope mode starts W at close(starts, free). Repeat k times, unioning **all** one-step results over W before closing again. Finally include every legal recipe with operands and result in W. By induction every value appearing with ≤ k paid helpers belongs to W. The union can mix incompatible paths, but the selection, rank and budget constraints restore joint feasibility. Only this complete construction plus a definitive infeasible solver status can exclude k in the relaxation. Record model version, parameters and graph digest. Cross-check small negative decisions by U2.

**Limits and exit.** Start with at most 250 values and 10,000 recipes per model. On overflow abandon the complete claim, optionally retry as restricted. UNKNOWN, MODEL_INVALID, a time limit without a witness, and numerical or solver errors never prove infeasibility. Compare against U2 on F1–F4 and F8 below. Remove one essential helper and test a pair of mutually dependent recipes. Measure build time separately from solve time. Continue only if joint recipes improve verified length or solve more decisions per CPU second.

### U7. Bound the number of shared helpers

**Depends on U2. Covers R2–R4.** Add a side-effect-free callback. Its result is in additional helpers, never instructions. Keep the caller's free set intact. Use a null callback inside recursive subqueries to prevent reentry.

1. Compute optimistic layers as in U6 without a solver dependency. At layer zero close the held pool. At each layer add all pair results simultaneously and close again. If any goal is missing after a fully generated layer j, return at least j+1. A present goal only establishes membership in an optimistic pool. Stop on incomplete generation and retain only the last proved lower bound.
2. Select up to four goal pairs or triples per node whose one-helper masks overlap least. Use exact U2 subqueries at budgets zero through min(2, remaining). If a budget b is excluded, raise the bound to at least b+1. A timed-out subquery adds nothing beyond previously established failures. Cache by limit, full closed pool, free set, subset and budget. Do not reuse a failure from a smaller operand pool on a larger one.
3. Take the maximum across layers, subset bounds and zero. To prune when remaining is r, a return value above r suffices. Do not sum bounds for disjoint goals. Use a separate, fully generated mask index only if repeated subset probes dominate runtime.

**Exit.** For every small reachable closed state check 0 ≤ callback ≤ independent remaining helper optimum. Test F2 for shared work, F3 for joint incompatibility and F4 for free targets. Compare no callback, layers only, subsets only and both. Initially cap oracle work at 20% of the parent time and charge it to the same node budget. Keep a callback only when it improves total decision time or proof coverage.

### U8. Adaptive parallel Pulse

**Depends on U2 and U5a. Covers R2–R4.** Defer until profiling shows substantial serial search after preprocessing and at least two independent branches. Prefer parallelism across puzzles for throughput. This unit tests latency within a hard puzzle. Use separate processes with immutable inputs and local caches.

- Close the root. Handle an already solved query and zero budget locally. Fully enumerate and deterministically number its first helpers. Queue each root child exactly once at the original k using U2's first-helper option. A worker requests the next task when idle. Compare static round-robin with dynamic assignment. A partial root enumeration forces unknown on a negative outcome.
- The coordinator owns the task ledger, remaining aggregate tokens, and best witness for this puzzle and scope. Re-evaluate a returned recipe sequence before accepting it. Publish only a decreasing verified bound with a version. A relaxed witness can reduce a relaxed optimization cutoff. Only a replayed physical program can reduce a physical cutoff.
- For a fixed decision, one valid success ends the search. Otherwise require definitive failures from every child for the same original budget. A killed worker, lost task, withheld branch, stale cutoff or unfinished task prevents a negative claim. Retry at most once within the same budget. Record task IDs to reject duplicate completions.
- Initially distribute node tokens in batches of 256 and return unused tokens. Track total CPU across processes and poll memory from the parent. Avoid multiplying budgets by worker count. Disable parallel execution when the host cannot meter the aggregate. Separate throughput results from latency.

**Exit.** Test one and two workers against serial on F1–F4, then inject duplicate messages, delayed responses and a worker failure. Verify identical definitive outcomes on complete runs and no false negatives on interrupted runs. Keep dynamic scheduling only if it lowers median time to the first verified improvement or proof at equal aggregate CPU. Otherwise retain independent puzzle workers.

---

## Search procedures and fixtures

### Reference pseudocode for owners

**U1 and U2.** Closure adds only newly reachable free values. The helper cost of these steps is zero. Witness length still includes every produced value.

```text
visit(A, k):
    A, prefix = close(A, free)
    if goals subset A: return success(prefix)
    if k == 0: return failure
    if budget interrupted: return unknown
    if a compatible exhausted record excludes k: return failure
    if admissible_bound(A, k) > k: return failure
    children = enumerate every distinct legal new helper with one witness
    incomplete = enumeration interrupted or any branch omitted
    for h in children ordered by expected reuse, then value:
        ans = visit(A union {h}, k - 1)
        if ans succeeded: return success(prefix + recipe(h) + ans.recipes)
        if ans unknown: incomplete = true
    if incomplete: return unknown
    cache exhausted budget k for this unrestricted state
    return failure
```

A fixed root child bypasses the unrestricted root failure write. On interruption inside close or bound construction, either use previously proved facts or return unknown. Use DFS first. In queued mode a paused branch remains outstanding until completion. Keep prior valid lower bounds even when an optimization run times out.

**U3.** Start with the actual prefix, window size as U and empty backward replacement. Maintain forward historical hits including starts.

```text
for each forward label (registers, hits, g):
    reject a dominated label or one with g + certified_remainder >= U
    try matching backward labels and replay complete splices
    if a full replay improves U: store the shorter replacement
    if cheaper descendants remain possible:
        enumerate legal operand and destination choices, including source overwrite
        update hits from the new output, retain parent and enqueue or dive
return best splice and exactness only for budgets fully ruled out
```

Do not cache a queued label as exhausted. A discarded branch based on a shorter incumbent proves nothing about a larger budget that already admits that incumbent. If a search finds a shorter window, distinguish the successful original decision from any subsequent proof of minimality.

**U4 and U5.** Use identical starting pools for each comparison.

```text
for each construction state:
    retain the ordinary split-beam option
    group candidate recipes by shared helper across remaining targets
    for each shortlisted bundle:
        remove duplicated definitions, reject cycles and score the union
        materialize on a private copy, update all incidental hits and finish
    squeeze each completed DAG and replay the emitted program
for each arm and puzzle:
    report raw result first, then retain the shorter verified incumbent
```

Limit the initial U4 experiment to eight shortlists per puzzle and two candidate rollouts per shortlist. Charge the fallback path too. U5 records a missing candidate when the cap interrupts a rollout. A failed allocation never excludes other schedules.

### Deterministic fixtures

Unless specified, use value limit 10, fresh registers for tiny relaxed witnesses and unlimited retention for helper counts. Letters in the witness column denote values. Physical examples use zero-based slots. Count only distinct targets absent from starts.

| ID | Inputs and goal | Required result |
|---|---|---|
| F1 | Starts {2}, T={2,4,8} | 0 helpers, 2 writes via 4 and 8. Subset {8} still costs 0 helpers. |
| F2 | Starts {2,3}, T={10,12}, limit 60 | 1 helper, 3 writes via 5,10,12. With two registers overwrite slot 1 each time. Both historical hits count. |
| F3 | Starts {2}, T={3,8} | 2 helpers, 4 writes. Budget 1 infeasible although both singleton goals cost 1 each. |
| F4 | Starts {2}, T={4,8}, goal {8} | Full free set gives 0 helpers. Changing free to {8} gives 1. Cache entries must differ. |
| F5 | Starts {2}, T={256}, limit 256 | 2 helpers, 3 squarings. After the first helper no target is available. |
| F6 | Two slots initially (2,3), exit requires both 10, no historical obligation | At least 3 writes. Make 5 in slot 1, then 10 in slot 0 from slot 1 twice, then 10 in slot 1 the same way. |
| F7 | Slots (2,3), window writes 5 to slot 1. Suffix doubles slot 1 into itself. T={5,10} | Exit requires slot 1 = 5. Window must hit 5. Suffix covers 10. Minimum window length 1. A swapped exit fails. |
| F8 | Starts {2}, goal {8}, free {8}. Restricted W={2,8} | Restricted failure, relaxed success at k=1 via 4. With only recipes 4=8/2 and 8=4+4 selected in a candidate graph, positive rank constraints reject the cycle. |
| F9 | Pool {2,3}, limit 10 | New one-step outputs exactly {1,4,5,6,9}. No inexact 3/2, no zero. Extension by 5 enables 10 from 5+5. |
| F10 | Starts {3}, T={72}, limit 100 | Diamond witness 9=3×3, 81=9×9, 72=81−9. It needs 3 writes since no pair from {3} plus one of {1,6,9} produces 72. Verify the shared intermediate and exact depth. |

---

## Verification Contract

- V1. Run `PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py'` for the proposed standard-library tests. Validate every returned instruction sequence independently. Include initial target hits, a hit immediately overwritten, duplicate required slots, pass-through slots, suffix-only hits, self-operations, a diamond and a helper with no immediate target. Verify that deleting a branch or forcing a deadline cannot produce a false proof.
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
