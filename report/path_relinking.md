# Path relinking for the Elf Calculator: literature, design and prototype

Status: research + prototype (`src/santa/path_relinking.py`, new file, not registered in `POLICIES`).
Prototype result: **about −6% vs `submissions/v8.csv` at ≤ 10 s per puzzle** (−5.99% on 6 held-out puzzles,
−6.74% on 10 design puzzles), every program verified with `santa.verify.check_program`. The gain comes from the
local search that path relinking needs (a ruin-and-recreate on a value-level view of the program); the relinking
step itself adds about 0.1–0.2% (2 of 16 puzzles), and −7.13% needs 30–50 s per puzzle.

## 1. Literature

### 1.1 The "survey by Villegas (Universidad de Antioquia)"

**No survey, tutorial or review on path relinking authored by a Villegas was found**, under either "Juan Pablo
Villegas" or "Juan G. Villegas" (8 web queries: both names, the affiliation, "survey / review / tutorial /
chapter / handbook", and the Spanish term "encadenamiento de trayectorias"). The search engine returned no
document at all for "Juan Pablo Villegas" with path relinking. The person is almost certainly **Juan G. Villegas** (Universidad de Antioquia, Medellín);
his path-relinking work is an application paper, not a survey:

| Ref | Citation | Verification |
|---|---|---|
| [V11] | J. G. Villegas, C. Prins, C. Prodhon, A. L. Medaglia, N. Velasco. "A GRASP with evolutionary path relinking for the truck and trailer routing problem." *Computers & Operations Research* 38(9):1319–1334, 2011. | Title, authors, venue, volume, pages confirmed by search results (DBLP record `journals/cor/VillegasPPMV11`). DOI 10.1016/j.cor.2010.11.011 as given in a search-result summary; **not checked against the publisher page** (dblp.uni-trier.de and arxiv.org are outside this session's allowed network hosts and would have to be allowed to fetch the records). |
| [V10] | Same authors. "GRASP/VND with path-relinking for the truck and trailer routing problem." TRISTAN VII, Tromsø, June 2010. | Confirmed by search results (HAL record hal-02892334). |
| [V13] | Same authors. "A matheuristic for the truck and trailer routing problem." *EJOR* 230(2):231–244, 2013. | Confirmed (RePEc). Not PR, but relevant: routes of local optima become columns of a set-partitioning model. |

Note that A. L. Medaglia (co-author of [V11]) is also the author of the pulse papers that P3/P5/P6 are based on.

What the search snippets confirm about [V11]: a route-first cluster-second GRASP with VNS-type local search;
path relinking tested in three roles (post-optimisation, intensification inside GRASP, and evolutionary path
relinking, EvPR); all PR variants beat previously published methods; GRASP + EvPR reaches average gaps below 1%
to best-known solutions. Details beyond that (distance measure, elite-set size) were **not read in full text**
and are marked as such below.

### 1.2 Surveys actually available

| Ref | Citation | Verification |
|---|---|---|
| [L25] | M. Laguna, R. Martí, A. Martínez-Gavara, S. Pérez-Peló, M. G. C. Resende. "Greedy Randomized Adaptive Search Procedures with Path Relinking: An analytical review of designs and implementations." *EJOR* 327(3):717–734, 2025. DOI 10.1016/j.ejor.2025.02.022. Preprint: "20 years of GRASP with Path Relinking", arXiv:2312.12663 (Dec 2023). | Citation and DOI confirmed by search results (RePEc). Covers ten PR implementations, tested on linear ordering and max-cut. Full text not read. |
| [RR05] | M. G. C. Resende, C. C. Ribeiro. "GRASP with path-relinking: recent advances and applications." In *Metaheuristics: Progress as Real Problem Solvers*, Springer, 2005. | Confirmed (Springer listing). |
| [RR10] | C. C. Ribeiro, M. G. C. Resende. "Path-relinking intensification methods for stochastic local search algorithms." *J. Heuristics* 18:193–214, 2012 (Optimization Online 2010). | Existence confirmed; **journal volume/pages from memory, unverified**. |
| [GLM00] | F. Glover, M. Laguna, R. Martí. "Fundamentals of scatter search and path relinking." *Control and Cybernetics* 29(3):653–684, 2000. | Confirmed (journal PDF header shows vol. 29; one reference list misprints 39). |
| [HG06] | S. C. Ho, M. Gendreau. "Path relinking for the vehicle routing problem." *J. Heuristics* 12:55–72, 2006. DOI 10.1007/s10732-006-4192-1. | Confirmed (Springer). Tabu search + PR beats pure tabu search. |
| [G97] | F. Glover, "Tabu search and adaptive memory programming", 1997; F. Glover, "A template for scatter search and path relinking", LNCS 1363, 1998. | **From memory, unverified.** |

### 1.3 Design choices in the PR literature

The descriptions below are the standard ones from [GLM00], [RR05], [RR10]; they are written from prior
knowledge of those papers, not from full texts fetched in this session.

| Choice | Options | What is usually reported |
|---|---|---|
| Initiating / guiding solution | The path starts at the initiating solution and adds attributes of the guiding one. | The neighbourhood of the *initiating* solution is explored most thoroughly (many moves available at the start, few at the end). |
| Forward | initiating = worse, guiding = better | Cheapest to justify, explores around the worse solution. |
| Backward | initiating = better, guiding = worse | Usually better than forward, because good solutions tend to lie near the better end. |
| Back-and-forward | both directions | Best quality, twice the time. |
| Mixed | the two ends alternate roles; paths meet in the middle | Explores both neighbourhoods at the cost of one path. |
| Truncated | follow only the first fraction of the path | Most improvements are found close to the ends, so most of the gain for a fraction of the time. |
| Greedy randomized adaptive PR | choose the move at random among the best few | Many different paths between the same pair; diversification. |
| Evolutionary PR (EvPR) | relink all pairs of the elite set, insert the results, repeat until no change | Post-optimisation of the pool; in [V11] the best variant (<1% average gap). |
| Move / distance | symmetric difference of solution attributes: edges (routing), positions in a permutation (Hamming), "broken pairs" for giant tours | A move must reduce the distance by ≥ 1, so path length = distance. Solutions must share structure for intermediate points to be good. |
| Elite pool | small (≈ 5–20). Admission: better than the worst member *and* sufficiently different; replaces the most similar member that is worse | Quality and diversity both matter; a pool of near-duplicates gives short useless paths. |
| Local search | applied to the best point(s) of each path, since path points are rarely local optima | The combination PR + local search is what produces improvements; PR alone rarely beats both ends. |
| Infeasible path points | allowed when a repair or penalty exists ([HG06] walks through infeasible solutions) | Useful when feasibility is tight. |

## 2. What is a solution, a distance and a move here

### 2.1 Three candidate representations

| | Representation | Verdict |
|---|---|---|
| (a) | ordered list of targets + one expression tree per target | Plans are only valid for the register contents at the time they were made; importing a plan needs a full re-plan of everything after it. Evaluation costs one policy run. Rejected. |
| (b) | set of intermediate (non-target) values | No information on how values are built; needs a constructor per evaluation. Rejected as the primary form, but it is the *distance* of (c). |
| (c) | **definition table**: `defs[v] = (op, a, b)` for each value the program produces (first production; registers forgotten) | **Chosen.** Order-free, exact O(N) cost, moves are dictionary updates. |

### 2.2 Definition table (c)

- **Lift.** Replay a valid program and record the first definition of every non-starting value (`lift`).
- **Cost.** `cost(defs) = |closure(targets)|`, the number of non-starting values among the targets' ancestors.
  One instruction per value, so this is the program length after dead-code and duplicate removal.
- **Validity.** Each definition was replayed under the puzzle's rules, so it is arithmetically legal
  (positive, exact, ≤ `value_limit`) in *any* program that holds its two operands. A mixed table is therefore
  valid iff it is
  1. closed (every operand is a starting value or has a definition),
  2. acyclic (mixing two tables can create `x` from `y` and `y` from `x`),
  3. schedulable with ≤ 48 live values.
- **Realise.** `kahn_order` sorts topologically following the source program's positions; new values are placed
  just before their first user. `emit` frees a register at the exact last use of its value (the full program is
  known, so no LRU guess). If more than 48 values are live the point is rejected. `Machine` is *not* used, as its
  LRU eviction can drop a value that is still needed.
- **Distance.** Number of needed values whose definition differs from the guiding table's (or that the guide
  does not have).
- **Move toward the guide G.** Pick a value `v` with `cur[v] != G[v]` and adopt G's definition, in two variants:
  - *truncated import*: copy G's ancestors of `v` only down to values the current solution already has
    (cheapest; may create a cycle, which the closure pass detects, and the move is discarded);
  - *full cone import*: copy G's whole ancestor cone of `v` (always acyclic, since a cone is closed under G).
  Then recompute the closure, which garbage-collects whatever is no longer referenced. Each move sets at least
  one definition to G's and none away from it, so the path ends at G.
- **Move evaluation.** One closure pass, O(N) with N ≈ 30–400 values; no planner call and no replay.

## 3. Finding 1: pure relinking between programs of different policies did not work (2 puzzles profiled)

Cost along greedy paths (best move at each step) between the best distinct programs in `v1..v8.csv`:

| Puzzle | Ends | Costs along the path |
|---|---|---|
| scored_0101 | 164 → 167 | 165, 166, 168, 170, … 177 … 201, 166 |
| scored_0101 | 181 → 164 | 181, 183, 186, … 223, 204, 199, 197, 190, 164 |
| scored_0001 | 347 → 415 | 353, 361, 373, 386, … 576, 564, 412 |
| scored_0001 | 443 → 347 | 436, 436, 437, 437, 440, 565, … 631, … 347 |

- Every path is a hill: the midpoints are 20–70% worse than the ends. No path point beat the better end on the
  puzzles tried.
- Cause: the programs share almost nothing beyond targets and tiny numbers. Over the 15 non-trivial puzzles of
  §6, the two shortest distinct programs in `v1..v8.csv` share only **8–26 non-target values** (scored_0101: 14
  of 164; scored_0001: 16 of 347; scored_0551: 26 of 252). Two `bd_backward_demand` configurations of the same
  puzzle share more (scored_0001: 72 of 347), which is the kind of pool PR needs (§9 item 5). Each policy builds
  its own hub system, and a target's definition only pays off together with the hubs it was planned against, so importing it
  drags in a private chain.
- Small gains appear only at the *worse* end (415 → 413, 181 → 179, 443 → 436), which is the dead-code and
  duplicate removal of the lift, not relinking.
- Lifting alone is nearly neutral on the best programs (347 → 347, 215 → 214), consistent with the earlier
  finding that P7 `polish` removes nothing.

This matches §1.3: PR needs elite solutions that share structure, and path points need a local search.

## 4. Finding 2: the local search on the definition table is the real gain

`replan_pass` (single-value ruin and recreate):

```
for v in values of cur, largest first:
    K = closure(targets) with v treated as a leaf       # drops v's exclusive ancestors
    skip if |cur| - |K| < 2                              # v already costs one instruction
    D = values that depend on v
    S = starting values ∪ (K \ D)                        # every value of the program that v may use
    tree = Planner(S, value_limit, budget=300, beam=3).plan(v)
    if |K| + cost(tree) < |cur| and the new table is acyclic and realisable in 48 registers:
        cur = closure of (K + tree)                      # first improvement
repeat passes until no move improves (max 4) or the deadline
```

Why it beats the forward policies: when a policy builds `v`, the Planner sees only the ≤ 48 values in registers
at that moment. Here it sees **all** values of the finished program that do not depend on `v`, including ones
built later and ones already evicted (typically 100–300 values), so far more 1- and 2-step constructions exist.
Reuse is paid for only in register width, which `emit` checks exactly.

Complexity per pass: N closure passes (O(N) each) plus one Planner per candidate with an exclusive cone ≥ 2.
The Planner constructor enumerates all pairs of S, O(|S|²) ≈ 0.05–0.3 s for |S| = 100–300, which is the
bottleneck: 2–10 s per puzzle on a loaded CPU for 150–400-instruction programs.

## 5. Proposed policy: `pr_relink`

```
improve(puzzle, programs, time_limit = 10 s):
    pool  = 4 shortest distinct programs available for the puzzle
    elite = []
    for prog in pool (60% of the time for the best one):
        defs  = lift(prog);  defs = descend(defs)          # replan passes to a local optimum
        elite.add(realise(defs))                            # verified program
    for (I, G) in both directions of the two best elite members:      # back-and-forward PR
        path = greedy relink I -> G on definition tables              # §2.2 moves, O(N) each
        for the 3 best realisable interior points:                    # truncated: interior, near the ends
            defs = descend(point);  keep if shorter
    return shortest verified program                                  # never longer than the input
```

| Design choice | Setting | Reason |
|---|---|---|
| Elite pool | the 4 shortest distinct programs per puzzle (in practice from different policies), each taken to its R&R local optimum | Diversity comes for free from the different policies; quality from the descent. Picking one per policy family explicitly is a possible refinement, not implemented. |
| Direction | back-and-forward between the two best | Paths are short to evaluate (O(N) per move). |
| Move selection | greedy (lowest cost) | Greedy-randomized selection is the natural extension for more paths. |
| Truncation | descend only from the 3 cheapest points, which lie near the ends | Midpoints are 20–70% worse (§3). |
| Local search | `descend` (R&R) at path points | Without it no path point improves. |
| Feasibility | cycle → discard move; width > 48 → discard point | Keeps every evaluated point exactly valid. |

Complexity of one path: ≤ N steps × (candidates ≤ N) × O(N) closure, in practice 0.5–4 s in Python for
N = 150–350 (truncated by a deadline). The descents dominate.

## 6. Prototype results

All runs single-process on the shared machine (load ≈ 7), pool = distinct programs of `v1..v8.csv` (plus four
`bd_backward_demand` configurations in set 1). Every output passed `check_program`. No mitm programs were in
the pool (`submissions/` held no `mitm_part_*.csv` at the time), so all gains are relative to v8 only; how much
R&R still finds on mitm programs is untested.

Only column A of set 1 and all of set 2 respect the 10 s per puzzle budget; columns B and C of set 1 took
30–50 s per large puzzle.

**Set 1** (`scored_0001, 0101, …, 0901`; used while designing; generous time: up to 10 s for A, 5 s per further
pool member, ≈ 4 + 9 s per direction for C):

| Puzzle | v8 | A: R&R on v8 | B: + R&R on 4 more pool members | C: + PR and R&R at path points |
|---|---:|---:|---:|---:|
| scored_0001 | 347 | 338 | 338 | 338 |
| scored_0101 | 164 | 147 | 147 | 147 |
| scored_0201 | 215 | 198 | 198 | 198 |
| scored_0301 | 4 | 4 | 4 | 4 |
| scored_0401 | 32 | 31 | 31 | 31 |
| scored_0501 | 195 | 167 | 167 | 167 |
| scored_0601 | 155 | 145 | 145 | 145 |
| scored_0701 | 29 | 29 | 28 | 28 |
| scored_0801 | 132 | 127 | 125 | **123** |
| scored_0901 | 18 | 18 | 18 | 18 |
| **Total** | **1,291** | **1,204** (−6.74%) | **1,201** (−6.97%) | **1,199** (−7.13%) |

**Set 2** (`scored_0051, 0151, …, 0551`; not looked at before; `improve(...)` with a hard 10 s per puzzle):

| Puzzle | v8 | `improve` | Source of the best |
|---|---:|---:|---|
| scored_0051 | 420 | 419 | R&R |
| scored_0151 | 31 | 31 | – |
| scored_0251 | 351 | 322 | PR point + R&R (R&R alone: 323) |
| scored_0351 | 229 | 205 | R&R |
| scored_0451 | 152 | 141 | R&R |
| scored_0551 | 253 | 232 | R&R |
| **Total** | **1,436** | **1,350** (−5.99%) | |

Reading the numbers:
- R&R on the best program gives almost everything. Multi-start over the pool adds ≈ 0.2%, PR another
  ≈ 0.1–0.2% (2 puzzles out of 16 improved by 1–2 instructions).
- A worse starting program overtook the best one after R&R on 2 of 10 puzzles in set 1 (scored_0801: the
  143-instruction program reached 125, the 132-instruction v8 program 127; scored_0701: 28 vs 29), by at most 2
  instructions. The best program therefore gets the largest time share (60%), not all of it.
- Very large programs are time-limited: scored_0051 (420 instructions) improved by 1 in 10 s, and scored_0001
  reaches 332 without the register check but only 338 with it.

## 7. Expected gain

| Component | Estimate on the scored set | Basis |
|---|---:|---|
| R&R descent on the v8 programs | −5% to −7% (≈ 208k → 194–197k) | 16 puzzles, −6.0% / −6.7%; small sample, so ±2 points. Tiny puzzles gain nothing; 150–250-instruction puzzles gain 6–14%. |
| Multi-start over the policy pool | −0.2% | set 1, column B |
| PR between R&R optima | −0.1% to −0.2% as prototyped | set 1 column C, set 2 |
| PR after the changes in §9 | perhaps −0.5% to −1% | speculative: needs a pool of *similar* local optima |

Why combining policies gives so little here, although different policies win different puzzles (v8 wins:
bd 523 puzzles over v4, learned_v2 327 over v7): the per-puzzle winner is decided by the hub system as a whole,
not target by target. A program is not a set of independent per-target plans that can be exchanged; the
exchange unit that works is "re-plan one value against everything", which needs no second parent.

## 8. Risks

- **Sample size.** 16 puzzles; scored puzzles have no family label, so the gain per family is unknown.
- **Time.** 10 s per puzzle ≈ 2.8 h single-core for 1,000 puzzles (≈ 45 min on 4 free cores). The run is
  deadline-driven, so results vary with CPU load, like P3/P4/P5.
- **Register width.** The scheduler is a heuristic (source order); it rejects points that a better pebbling
  order might realise. Rejection is safe but loses gains on bd-style programs that already hold ≈ 40 values.
- **Validity.** Every candidate is replayed by `check_program` inside `realise`, and `improve` only replaces the
  input by a shorter program that passed. `check_program` raises if a candidate were ever invalid (not observed),
  so the caller should wrap `improve` in the same try/except and timeout as the other policies and keep the
  input program on any exception.
- **Planner bias.** R&R inherits the Planner's arc set (radix, ±, halving); the mitm oracle would find more.

## 9. Experiment plan

1. **Ship R&R first.** Register `improve` as a post-pass over v8 (or any best-of file), 10 s per puzzle, 4
   workers. Check the total against the −5% to −7% estimate. Keep the shorter program per puzzle.
2. **Speed.** Build the Planner's pair table once per pass and filter by dependency instead of rebuilding per
   value; expected ≥ 5× more moves per second, which matters for programs over 300 instructions.
3. **Better oracle in R&R.** Use `learned_v2`'s cost model or `mitm_oracle` level sets as the re-planner.
4. **Group moves.** Ruin 2–3 related values at once (a hub and its users), re-plan cheapest-first.
5. **PR where it can work.** Build the elite set from *similar* local optima: R&R runs from the same program
   with different value orders / random tie-breaks (GRASP-style), so paths are short and midpoints stay good;
   then EvPR over that pool as in [V11]. Measure the share of path points that beat both ends; drop PR if it
   stays below 5%.
6. **Set-covering alternative ([V13]).** Pool all definitions of all elite tables as alternatives per value and
   choose a minimum closed acyclic subset (a small Steiner-type integer program; no MILP solver is installed
   here, `scipy` is missing). This is the exact version of what PR samples.
7. **Width.** Try a second scheduling order (targets by fewest new live values) before rejecting a point.

## 10. Files

- `/home/user/kaggle-santa-2026/src/santa/path_relinking.py`: `lift`, `closure`, `kahn_order`, `emit`,
  `realise`, `relink`, `replan_pass`, `descend`, `improve` (entry point), `path_relink_pool` (pure PR, the
  negative result of §3).
- Scratch drivers and logs: `/tmp/claude-0/s/919499637705/scratchpad/pr/` (`exp.py` + `exp.log` for set 1,
  `imp.py` for set 2, `diag.py` for the path profiles).
