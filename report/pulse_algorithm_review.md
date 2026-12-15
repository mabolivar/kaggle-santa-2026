# Pulse algorithm (Medaglia et al.) review and transfer to Santa 2026 "Elf Calculator"

## Summary
The pulse algorithm (Lozano & Medaglia 2013) is a recursive depth-first enumeration ("pulse propagation") over a graph, made practical by four prunings: infeasibility, bounds (vs. an incumbent), dominance and (in later work) rollback, plus cheap precomputed lower bounds (backward Dijkstra per resource). It spawned a family of exact methods for constrained/elementary/biobjective/robust shortest paths and orienteering. Web search found no peer-reviewed 2021-2026 stochastic/time-dependent/GPU pulse papers by the Uniandes group; only independent follow-ups (PathWyse library, APULSE preprint). Details of pruning rules below come from abstracts and secondary snippets, not full texts, so treat them as "as commonly described".
For Santa 2026: pulse transfers best as (1) an incumbent-pruned DFS/branch-and-bound over *how to build each target* (a resource-constrained shortest path in "value space"), seeded by the greedy solution, and (2) a whole-program DFS with a lower-bound heuristic (remaining new targets) used as a polisher on small/tiny puzzles. It will not by itself close a 9.4x -> 4.6x gap; the gap is mostly about construction quality (sharing intermediates), which search must target explicitly.

## Paper list
| # | Citation | Venue / DOI | Problem |
|---|---|---|---|
| 1 | Lozano & Medaglia (2013). On an exact method for the constrained shortest path problem | Computers & OR 40(1):378-384, doi:10.1016/j.cor.2012.07.008 | CSP / WCSPP |
| 2 | Bolívar, Lozano & Medaglia (2014). Acceleration strategies for the weight constrained shortest path problem with replenishment | Optimization Letters 8:2155-2172, doi:10.1007/s11590-014-0742-x | WCSPP with replenishment |
| 3 | Duque, Lozano & Medaglia (2015). An exact method for the biobjective shortest path problem for large-scale road networks | EJOR 242:788-797, doi:10.1016/j.ejor.2014.11.003 | Biobjective SP |
| 4 | Duque, Lozano & Medaglia (2015). Solving the orienteering problem with time windows via the pulse framework | Computers & OR 54:168-176, doi:10.1016/j.cor.2014.08.019 | OPTW |
| 5 | Lozano, Duque & Medaglia (2016). An exact algorithm for the elementary shortest path problem with resource constraints | Transportation Science 50(1):348-357, doi:10.1287/trsc.2014.0582 (published online 2014) | ESPPRC |
| 6 | Duque & Medaglia (2019). An exact method for a class of robust shortest path problems with scenarios | Networks, doi:10.1002/net.21909 (volume/pages unverified) | Robust SP (bw-robustness) |
| 7 | Cabrera, Medaglia, Lozano & Duque (2020). An exact bidirectional pulse algorithm for the constrained shortest path | Networks 76(2):128-146, doi:10.1002/net.21960 | CSP, up to 6M nodes/15M arcs |
| 8 | Salani & Basso (+ Giuffrida) (2023/2024). PathWise/PathWyse: open-source RCSPP library | arXiv:2306.08622; Optim. Methods & Software 39(2):298-320 (2024) per one secondary source (unverified) | RCSPP; independent group; uses pulse as DFS baseline |
| 9 | APULSE: scalable hybrid algorithm for RCSPP on large dense graphs | arXiv:2511.18236 (authors unverified); builds on pulse | RCSPP |
| 10 | MATLAB "Pulse method for CSP" (E. H. Orhan) | MathWorks File Exchange 74362 | Software, third party |

Other software: group Java implementation(s) of the pulse (e.g. "PulseLib"-style) were NOT located; (unverified). Theses (Bolivar, Duque, Cabrera at Uniandes) likely exist, not retrieved.

### Per-paper notes
1. **CSP pulse (2013).** DFS "pulse" carries (cost, resources). Prunes by (a) infeasibility: current resource + min-resource-to-target > limit (backward Dijkstra on each resource); (b) bounds: cost + min-cost-to-target >= incumbent; (c) dominance: store best cost per node/resource-label, drop dominated pulses. Reported ~40x faster than path-ranking on WCSPP benchmarks; later work (Sedeno-Noda & Alonso-Rodriguez) found enhanced ranking competitive.
2. **Replenishment WCSPP (2014).** Extends the pulse to resources that can be replenished. It adds three acceleration strategies: **path completion** (finish a partial path with a precomputed shortest path when that completion is feasible, which updates the incumbent early), **pulse queueing** (park pulses in a bounded queue and expand the most promising first, a DFS/best-first hybrid), and **best-promise** ordering. Reported speedups of up to 219× on networks with up to 15M arcs.
3. **Biobjective (2015).** Pulse generalised to Pareto fronts: prune a partial path if its (cost1, cost2) plus lower bounds is dominated by an incumbent front point; sorted exploration of successors.
4. **OPTW (2015).** General "pulse framework" with problem-specific pruning (time-window infeasibility, bound on collectable profit), plus parallelization. Closest analogue to "choose an ordered subset of targets".
5. **ESPPRC (2016).** Adds elementarity (no repeated nodes) via visited-set/bitset checks and strong bounds; shows pulse handles path-state with memory.
6. **Robust SP (2019).** Pulse with scenario-based objective; pruning against worst-case incumbents.
7. **Bidirectional pulse (2020).** Forward and backward pulses in parallel meeting at a midpoint; depth-limited DFS (mix of DFS/BFS) to avoid deep unpromising branches; improved bounds; scales to continental road graphs.
8-9. Independent confirmations that DFS pulse is strong on acyclic/large graphs but weaker on cyclic ones than label-setting hybrids.

## Core ideas of the pulse framework
- **DFS, not label queues:** memory is O(depth); good incumbents found early prune later work.
- **Lower bounds from relaxation:** per-node min-cost and min-resource to the sink (backward Dijkstra), computed once in preprocessing.
- **Primal bound:** initial incumbent from a heuristic (e.g. Lagrangian/greedy), updated on every improvement. Tight initial UB is worth most.
- **Infeasibility pruning** via min-resource bounds; **bound pruning** via cost + LB >= UB.
- **Dominance** with per-node stored labels (cost, resource) in discretised buckets; **rollback pruning:** if arriving at a node with a worse-cost-but-no-better... label than one already explored from that node, prune and (in later versions) prune ancestors whose subtrees are all dominated.
- **Ordering:** explore most promising successor first (lowest LB).
- **Bidirectional / depth-limited** search for huge graphs; parallelism by branching at the root.

## Application to Santa 2026
Mapping caveat: the Santa problem is not a graph with fixed arcs; "nodes" are sets of available values and arcs are instructions, so the state space is exponentially larger. Pulse ideas help when the state is kept small.

### Idea A (most promising): per-target construction as incumbent-pruned DFS ("pulse over decompositions")
- State: (current target residual or value v to build, multiset of values currently in registers R, cost so far). Arc: a generating instruction producing v or a sub-goal from registers (v = a*q + r, a*(q+1) - s, a +/- d, a*b, v = a/b inverse...). Sub-goals recurse (q, r, s must themselves be built or already present).
- Cost to go LB: 0 if v in R; 1 if v reachable by one instruction from R (check all pairs, O(|R|^2) with hash lookup); else >= 2. Because registers hold at most 48 values and values are huge, an LB of log-ish bit-length argument can be added: with max(R)=M, building v needs >= ceil(log_2(v)/log_2(max)) multiplicative steps if v>M^k (one op at most squares the max value: new value <= max(R)^2 or max+max... so steps >= ceil(log2(log v / log M)) ). This is a cheap admissible bound.
- Pruning: bound (cost + LB >= best known from greedy beam for this target, the primal bound); dominance (memoise (v, frozenset of relevant register values) -> best cost; with canonical hashing of R); infeasibility (value_limit, positivity, exact divisibility); register capacity (48) as the resource: prune if net new registers exceed free slots + evictable.
- Why useful: replaces beam-by-width with exact search under an incumbent; allows depth > beam depth. Budget: ~27 targets x 1000 puzzles, so cap nodes per target (e.g. 1e4-1e5) and keep greedy as fallback.
- Caveat: exactness per target does not give globally optimal (intermediates that help later targets are ignored) - mitigate by a secondary objective: prefer solutions leaving useful values (small multiples/divisors of remaining targets) in registers.

### Idea B: target ordering + intermediate sharing as ESPPRC/orienteering-like search
- Nodes = targets (plus candidate "hub" values such as gcds, near-common radices); arc cost c(t_i -> t_j | R) = cost of building t_j given values created so far (path-dependent, like resource-dependent cost in OPTW). State = (set of built targets as bitmask 27 bits, register set summary). Elementarity = each target built once (bitmask visited set, like ESPPRC).
- Bound: LB = number of unbuilt targets (trivial) + for each unbuilt target whether it is reachable in 1 step from the current R or from any value, lower-bound 1 each; plus dominance: same bitmask and register contents a subset of another's with >= cost -> prune.
- Prune with incumbent = greedy total (primal bound). Use limited discrepancy / depth-limited expansion (as in bidirectional pulse's depth limit) over the next-target choice (top-k cheapest) instead of always the smallest remaining target. Cheap test: does non-smallest-first ordering beat 9.4x?
- Caveat: state explosion; use beam over bitmask layers (pulse+beam hybrid) and only for shared/multiplicative/mixed families where ordering matters.

### Idea C: whole-program DFS with primal-bound pruning (small puzzles)
- State: register contents; arcs: all instructions (about 4*48*48*48 with symmetry reductions: commutativity, discard writes into already-useful registers, restrict outputs to values <= value_limit and "useful": must be able to reach a target; i.e. goal-directed pruning such as "value must be a divisor/neighbor/multiple-related to some target"). Bound: cost + (#unbuilt targets) >= incumbent. Bidirectional idea: backward from targets (t = a*b, t = a+d, ...) generating needed predecessors, meet with forward set. Realistic only for tiny puzzles or as local improvement of a suffix/window of the greedy program (re-optimise k consecutive instructions with the rest fixed).

### Honest caveats
- Pulse wins when good LBs exist; here only the trivial LB (#targets) is strong, so the gap 9.4x -> 4.6x cannot be proven away by bounds alone; the savings must come from heuristic structure (ordering, intermediate reuse).
- Numbers up to 1e18 mean the instruction branching factor is effectively unbounded unless arcs are restricted to "generator" forms (radix decompositions); completeness is lost.
- Time budget: 1000 puzzles; give each puzzle a fixed node budget; keep a per-puzzle never-worse guarantee (return the better of greedy and search).
- I did not find evidence of any pulse use on addition-chain or straight-line-program problems; this transfer is analogical, not established.

### Note on path completion (paper 2) for this problem
Path completion maps directly onto Santa: at any partial program, the greedy solver acts as the "completion". It returns a feasible full program immediately, which keeps the incumbent (upper bound) tight. Pulse queueing corresponds to the beam/budget compromise we already use in `Planner`.

## Recommended next experiments
1. **Incumbent-pruned DFS target builder** (Idea A) replacing/augmenting the beam for single targets with the admissible log LB; measure score vs beam on 'independent' and 'shared' families.
2. **Ordering search** (Idea B): try top-k next-target choices with depth-limited lookahead and bitmask+register-set dominance; compare to smallest-first.
3. **Window re-optimisation** (Idea C): destroy-and-repair on k-instruction windows of the greedy output with exact DFS (primal bound = window length); accept improvements. Cheap, never worse.
4. Profile where the 9.4x comes from by family (multiplicative targets should be near 1-2x trivial if factored; check these first).

## References
- Lozano L., Medaglia A.L. (2013). Computers & Operations Research 40(1):378-384. https://doi.org/10.1016/j.cor.2012.07.008
- Bolívar M.A., Lozano L., Medaglia A.L. (2014). Optimization Letters 8:2155-2172. https://doi.org/10.1007/s11590-014-0742-x
- Duque D., Lozano L., Medaglia A.L. (2015). EJOR 242:788-797. https://doi.org/10.1016/j.ejor.2014.11.003
- Duque D., Lozano L., Medaglia A.L. (2015). Computers & OR 54:168-176. https://doi.org/10.1016/j.cor.2014.08.019
- Lozano L., Duque D., Medaglia A.L. (2016). Transportation Science 50(1):348-357. https://doi.org/10.1287/trsc.2014.0582
- Duque D., Medaglia A.L. (2019). Networks. https://doi.org/10.1002/net.21909
- Cabrera N., Medaglia A.L., Lozano L., Duque D. (2020). Networks 76(2):128-146. https://doi.org/10.1002/net.21960
- Salani M., Basso S. (2023). PathWise. https://arxiv.org/abs/2306.08622
- APULSE. https://arxiv.org/abs/2511.18236
- MATLAB pulse: https://www.mathworks.com/matlabcentral/fileexchange/74362-pulse-method-for-the-constrained-shortest-path-problem
