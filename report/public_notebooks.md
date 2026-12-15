# Public Kaggle notebooks for Santa 2026: what they do, why they are at 124k, what to borrow

Date: 2026-12-15. Our best: v11 = 179,884. Public frontier: 124,450. First place: 119,800 (method not public).

**How this was done.** 17 notebooks were pulled with `kaggle kernels pull` and read as data (nothing was
executed, no dataset was downloaded). Sources are in
`/tmp/claude-0/s/919499637705/scratchpad/nb/<author>_<slug>/`. Numbers quoted from a notebook are the
author's own claims unless marked "measured here".

**Ground rule kept.** One notebook (dennis6886) embeds the 124,833 public frontier in its source. It was decoded
to the scratchpad **only** to measure per-puzzle lengths and structure (section 2). It was never used as a seed,
a pool member or a submission, and it is not in the repository. Both proofs of concept start from our own
programs only.

## 0. Summary

1. **The public 124k is not one algorithm.** It is a four-week relay: one construction method (Tony Li's backward
   dictionary beam, 191.9k) that konbu17 pushed to 146.5k in a *single run* and 142.9k as a portfolio, then graph
   rewrites / MILP recombination (→ 134k), then value-set LNS (→ 132k), then annealing and GPU "deep rebuilds"
   (→ 124.5k), with every team merging everyone else's per-puzzle best after each step.
2. **About 40k of our 55k gap is construction, not annealing.** Their best *single constructor run* scores
   146.5k; our whole 14-policy portfolio scores 188.1k before post-optimisation. The whole annealing era
   (22 Nov → 16 Dec, hundreds of 20-core hours plus a GPU, pooled over 200+ sources) bought only 7.8k.
3. **Three ideas explain most of it:** (a) plan against *all values ever built* (70–130 leaves, "virtual
   registers") and fit into 48 registers afterwards with a separate allocator; (b) a backward quotient/remainder
   beam over an exact 2-step dictionary of those leaves; (c) post-optimisation on the *value set* with exact
   meet-in-the-middle repair and **plateau acceptance**, instead of our strict-improvement re-planning.
4. **Proofs of concept (section 4), 8 puzzles of 127–244 instructions, single process.**
   Value-set LNS on v11: 1,520 → 1,455 (**−4.3%** in 60 s per puzzle, Python); re-running our `improve` on v11
   gives 1,513 (−0.5%). Virtual registers on `cheapest_next`: 2,021 at 48 registers → 1,651 planned with 128 and
   squeezed back into 48 (**−18.3%**); `learned_v2`: 1,889 → 1,596 (−15.5%), which beats the whole v10
   portfolio on these puzzles (1,621) with one policy in ≈ 5 s. The best end result is still v11 + LNS (1,455);
   the virtual-register pipeline plus LNS ends at 1,504.

## 1. Notebook by notebook

Only four of the notebooks contain a real algorithm in source form: konbu17 (Tony Li's solver), alexchilton
(Rudolph), Barbarich's `lns.cpp` (also embedded in leoprovorov), and goodpjw2008's descriptions of `elfopt` /
`triwalk` (description only; the C++ lives in a dataset we did not pull). The rest are merges and analyses.

### 1.1 konbu17 — "Wider Dictionary + Portfolio [163k]" (now 142,940) — **the construction everyone builds on**

Contains Tony Li's C++ solver verbatim (191,867 as published by him) plus konbu17's changes. Runtime: about 1,100
CPU-hours offline for the full file; 3 settings ≈ 3 h on Kaggle give 167,745. The notebook loads its own
precomputed dataset, but the beam code in it is complete and from scratch.

**Representation.** A *value plan*: `defs[v] = (op, a, b)` and a creation order. Registers are assigned by a
separate `compile()` step afterwards.

**Construction (per puzzle, targets ascending):**

```
setup: make 1 (s/s), a palette of powers of two 2^{1..8,10,12,16,20,24,32,40,48} by squaring,
       and odd constants 3,5,...,31                                  # "number system" scaffold
for target t in ascending order:
    leaves = palette + starts
           + previous targets, largest first, until N_DONE   leaves (52 → 72)
           + most recently created values    until N_RECENT leaves (56 → 88)
    dict   = every value reachable from the leaves in 0, 1 or 2 instructions      # exact, hashed and sorted
             cost-1: leaf∘leaf ; cost-2: (cost-1)∘leaf        (10^5–10^6 entries)
    beam search backward from t (width 3–100, ≤ 20 rounds); state = residual v, cost so far:
        v ← |v − a|,  a + v          a = one of the 8 sorted neighbours of v in each cost class,
                                     or any cost ≤ 1 entry whose difference/sum is in dict
        v ← q,  v = a·q + r          a cost ≤ 1 entry, r (or a − r) in dict        # quotient/remainder
        v ← diff >> k                when v ± a is divisible by 2^k (k ≥ 4)        # shifted
        v ← |a·b − v|                b = dict neighbour of v/a ("approximate quotient")
        terminal when v is in dict
        rank = instructions spent + ALPHA·log2(v)        (ALPHA = 0.18)
    materialise the chain into defs (shared sub-expressions are defined once)
compile(): depth-first by target; when all 48 registers are busy, overwrite the value whose next use is
           farthest (Belady) and rebuild it later if it is needed again
```

**konbu17's ladder (author's numbers, all 1,000 puzzles):**

| Step | Score |
|---|---:|
| Tony Li original (beam 3, leaves 52/56) | 191,867 |
| beam 100, same leaves | 184,072 |
| leaves 72/88, beam 10 (more leaves matter more than a wider beam) | 174,184 |
| leaves 80/128 (too many: about 10% of instructions are rebuilds of evicted values) | 186,965 |
| 50-setting portfolio of the beam solver | 165,055 |
| register-aware planner, cheapest target first, single run | 165,502 |
| re-allocator (evict by `rebuild cost² / distance to next use`, search over target emission order): 80/128 setting | 164,945 |
| **plan as if there were 128 registers, cheapest target first, then squeeze into 48** (single run) | **150,714** |
| + one step of lookahead (6–8 candidates, keep min of `own cost + 0.4 × remaining cost`) (single run) | **146,516** |
| + tail re-solve, CP-SAT recombination of several programs, exact MITM on small puzzles, exact rewrites | 142,940 |

Other operators described (no code): tail re-solve (keep first K targets, re-solve the last 6–10 with another
seed: shorter one time in five); recombination (union of the values of all programs for a puzzle; recipes =
every definition used plus every single operation among candidates; CP-SAT picks the smallest closed acyclic
set; best below 150 instructions; 438 final programs came from it); exact rewrite pass (re-derive each
instruction from registers defined at that point; 41 puzzles).

**Registers.** "Once the allocator is available, the 48-register limit matters much less than it seems": plans
made for 128 registers need fewer than 100 extra instructions in total over 1,000 puzzles.

### 1.2 alexchilton — "Rudolph the Red-Nosed Register Allocator" — independent re-implementation, own ablations

Runs from scratch inside the notebook (≈ 8 h for all puzzles on 4 CPUs); the published score is a merge, but the
own-solver ablation table is the most useful thing in any notebook. Same mechanism as 1.1 (backward reduction
`v = c·f ± r` over a 2-step dictionary, beam ranked by cost + α·log2(residual), Belady allocator).

| Arm (author's numbers) | Practice | Scored |
|---|---:|---:|
| beam + 2-step dictionary, width 10, 60/80 leaves | 36,574 | 177,553 |
| + **small leaves first** (up to 40 recent values below 2^16 are always leaves) | 34,560 | 168,592 |
| + best of six target orders (cheapest-first for the first k picks) | 33,516 | 164,169 |
| + beam 20, ruin-and-recreate of one target, pair ruin, allocator fixes | 33,340 | |
| + grow the dictionary when no recipe exists (squares of the 3 largest, doubles of the 3 smallest) | 33,153 | |
| + choose among near-best recipes by **distinct new values** (a value used twice counts once) | 32,842 | |
| + values the program already holds are free leaves | 32,689 | |

Lessons recorded there: accept a ruin-and-recreate move on *compiled* length, never on value count; a naive
depth-first allocator made public programs 26% longer, a creation-order schedule with dead-operand register reuse
recompiles them at exactly their own length; single-start puzzles need early squaring (their first target cost
2,107 instructions in total against 827 in public programs). Failed: product link `v = f·Y ± c`, divisibility
rank bonus, two-hub Euclid link, polishing the 141k merge with their own search (their search is the ceiling).

### 1.3 goodpjw2008 — "LNS + CP-SAT Recombine | LB 132,256" (engine `elfopt`, description only)

Starts from the merged public frontier (dataset `santa-2026-dag-lns-programs`). 20 CPU cores offline.

```
state: value DAG (one recipe per distinct value); registers assigned at the end
move:
  destroy  one target + its exclusive cone | 2–3 targets sharing helpers | a shared helper + the sub-tree it dominates   (k instructions)
  repair   rebuild with ≤ k−1 instructions (k for a plateau move) over EVERY other value of the DAG (100–280 values):
             depth ≤ 3 exactly, by hash inversion (T = w∘x ⇒ w = T−x, T+x, x−T, T/x, T·x, x/T)
             depth 4 by streaming 2-step values against a hash of needed values (meet in the middle)
             depth 5 by near-miss product search  T = X·Y ± R,  Y = sorted neighbour of T/X in (pool ∪ 1-step values)
  schedule topological order, ≤ 48 live values (list scheduling if not), registers by linear scan
  accept   if shorter, or equal with probability 0.3
```

Also runs, unchanged, Wang Jakie's graph-search strategies and Atakan Aldemir's multiplier-frontier /
interface-closure optimizers (not read here), and credits prvsiyan's `lns.cpp` for the design.

### 1.4 goodpjw2008 — "Triwalk Live Annealing | LB 125,012" (engine `triwalk`, description only)

Starts from the merged frontier. The notebook compiles `triwalk.cpp` from the dataset for a 90 s demo.

```
state: just the SET of values. Every a+b=c and a·b=c inside the set is a "triple"; any two members give the third.
       A set is a program iff the starting values generate all of it through triples (recipes are implicit).
moves:
  swap     add a value that takes part in ≥ 2 triples (one derives it, one helps someone else), drop one no longer needed;
           a pair table of all sums/differences/products/quotients of the set is kept up to date
  rebuild  remove a value and everything that exists only for it; re-derive it with 1–4 new values over all pair
           results of the remaining set, plus near-misses A·B ± R
  anneal   let the set GROW by useful values with probability falling from 2% to 0.05% ("programs first get
           longer, then collapse into a new structure")
  schedule a small order annealer fits each candidate into 48 registers before it counts
```

Measured by the author: 716 instructions saved in 346 h on 20 cores (≈ 2 per hour) on converged programs;
"fresh" programs (just changed by someone) yield 9× more per hour than converged ones; polishing a *different
lineage* (within 8% of the best length, < 70% shared intermediates) beats polishing the best program further;
programs of 200+ instructions barely improve because 88% of them sit at 48 live registers and the periodic
schedule check fails 86–100% of the time.

### 1.5 goodpjw2008 — "Deep Rebuild Annealing | LB 124,450" (the current top public notebook)

`submission.csv` is exactly the attached dataset file; the notebook itself is a dashboard, a referee and a merge.
The method is triwalk plus one GPU move, run on the author's machine (CUDA code not published):

```
deep rebuild of a large value X of the program, inside the annealing walk:
  (2,2) split   X = d1 ∘ d2, each of d1, d2 at most TWO instructions away from the rest of the value set   (≤ 4 new values)
  Horner chain  X = ((s ∘ c) ∘ b) ∘ a, a and b in the set, s one instruction away                           (3 new values)
GPU proposes candidates through a Bloom filter; the CPU re-derives each exactly; the referee replays the program.
```

Since 5 Dec, 278 of the author's own savings came from this move; ≈ 1.4 saved per 100 runs of 150 s on
programs of 150–179 instructions, 0.2 on 180+. Horner chains added 15% more shortening rewrites. In absolute
terms this stage is worth a few hundred instructions.

### 1.6 viktorbarbarich — "100k is probably out of reach" and leoprovorov — "Cut & Regrow" — **complete LNS source**

Both contain Barbarich's `lns.cpp` v3 (≈ 350 lines of C++). leoprovorov runs it for 8 minutes inside the notebook
on the public merge. This is the clearest statement of the post-optimiser that took the frontier from ≈ 132k to
≈ 124.5k.

```
state: ordered list V of the program's values; recipes are RE-DERIVED greedily on every build
       (derive(x): first a in D with x−a, a−x, x/a or a·x in D), so recipe choice is implicit
loop until time is up:
    if no improvement for RESET (30,000) moves and |V| > |best|: V ← best
    roots  = 1 random value (2 with probability 0.3), targets and helpers alike
    R      = roots + private cone (operands all of whose users are in R), up to cap = 3..10 (8..23 one time in 8)
    budget = (#helpers in R) − 1 + [plateau: +1 with p = 0.5] + [1..SLACK with p = 0.25]        # SLACK = 2
    D      = starts;  U = kept values in program order + targets in R
    closure(D, U): move to D everything derivable from D by one operation
    while U not empty:                                   # u = first value that is no longer derivable
        make(u, b ≤ 3 new values):
            b = 1   u = x ∘ d,  d in D, x in P1 = D ∘ D                         (hash set of all pair results)
            b = 2   u = x ∘ d,  x = y ∘ d',  y in P1                             (chain)
                    u = x ∘ y,  x, y in P1                                       (meet in the middle over P1)
            b = 3   u = w ∘ d,  w = x ∘ y,  x, y in P1                           (one time in 16, ≤ 40 w)
        closure(D, U)
    order values (topological, new values just before the cut), build, count peak live values;
    if peak > 48: greedy list re-scheduling that prefers steps which free registers (4 randomised tries)
    accept if length ≤ current; if longer, with probability PUP = 0.02 and only up to best + SLACK
```

Author's notes: "keeping equal-length results matters more than anything else here"; fresh restarts from the
newest merged file; ≈ 3 instructions per 32-vCPU machine-hour on the converged frontier; a 7-deep trick for one
target (`u ± g` for every existing g, then an exact 6-instruction search). On registers: 258 public programs peak
at 48 live values, but 223 of them can be re-ordered to ≤ 47 by an order/recipe annealer; without the register
limit the best known total would be only 2 lower. Proven lower bound 29,703; the author's guess for the optimum
is 110–120k.

### 1.7 asteriospanoras — "Best public score + dataset + fails" and "10 Hours Made 61% of the Savings"

Replay-only notebooks over their own dataset (134,185 at the time), with an analysis and 17 measured experiments.
Useful measurements: the first target of a puzzle costs ≈ 22 instructions against 4.3 for later ones (21,559 in
total at 134k); cost per target rises from 1 (≤ 4 bits) to ≈ 7 (60–64 bits); building each remaining target *on its
own* from the live registers costs 7.57 against 4.76 in public programs (+59%), so the gain is in shared helpers;
exact per-target re-synthesis up to depth 5 from the *live registers* finds nothing (E03–E06) because a target's
ingredients are often overwritten before it is made (E07); only 8% of practice targets are within 4 instructions
of the starts plus smaller targets (0% in `independent`). Their conclusion: cut a helper **together with all its
consumers** and re-price the group ("joint recipes", Atakan Aldemir / Ertuğrul Özer).

### 1.8 ozertuu ×3 (124,529 / 125,178 / 127,305), kindasomethin (124,906), dennis6886 (124,833), bikrambasnet1 (134,119)

- **ozertuu**: the code cells are a referee and a profiler over a dataset of programs. The engine names
  (`opt_helper_lns`, `opt_cluster_destroy`, `opt_tail_virtual`, `opt_deep_cone`, HiGHS "free-order lazy-cycle MILP
  union", GPU D2/D3 MITM) are **claims without code**. They match the families above: helper-group LNS, cone
  rebuild, MILP recombination over pooled recipes with lazy cycle cuts, Belady scheduling.
- **kindasomethin**: a strict per-puzzle union of 216 public sources with hashes. No search.
- **dennis6886**: a per-puzzle merge with the programs embedded in the source. No search.
- **bikrambasnet1**: 142,940 → 134,119 with "arithmetic graph rewrites" (replace a recipe when an existing value
  or shorter chain gives the same result; reverse a dependency by building the downstream value first and
  recovering its predecessor with the inverse operation; recipe recombination; rebuild groups of three targets
  jointly). Results are stored as replacements; the search code is in version 1, not read.

### 1.9 evgendvorkin — "Inside the Elf's Calculator"

An EDA and exposition notebook (addition-chain literature, family fingerprints, register use of the sample,
"bridges" between targets). No solver. Useful facts: median puzzle has 30 targets and 3 starts; 174 puzzles have
their largest target above 90% of `value_limit` (overshoot-and-subtract needs checking); near pairs per puzzle:
0 (`independent`), 1 (`mixed`), 4 (`shared`), 13.5 (`multiplicative`).

### 1.10 Where the 124k programs came from (lineage)

| Date / stage | Public total | What moved it |
|---|---:|---|
| sample | 1,490,379 | |
| Tony Li, backward dictionary beam + Belady | 191,867 | construction |
| leaves 72/88, small leaves first, order portfolios | 164–174k | construction |
| virtual 128 registers + re-allocator + lookahead (konbu17) | 146.5k single run | construction |
| + tail re-solve, CP-SAT recombination, exact rewrites | 142,940 | recombination |
| graph rewrites, MILP recipe selection, joint recipes, merges (18–20 Nov) | 141k → 134k | rewrites + merge |
| value-DAG LNS (prvsiyan, elfopt), graph search, multiplier frontier (22 Nov) | 132,236 | LNS |
| triwalk annealing, value-set LNS, GPU deep rebuild, 200+ merged sources (16 Dec) | 124,450 | annealing |

## 2. Gap analysis: why 124k against our 180k

### 2.1 The ladder side by side

| Stage | Public | Ours |
|---|---:|---:|
| Best cheap constructor, single configuration family | 174k (leaves 72/88) | 195.7k (`bd_search`), 195.7k (`mitm_fast`) |
| Best constructor, single run | **146.5k** | — |
| Whole constructor portfolio | 142.9k (with recombination) | **188.1k** (v10, 14 policies) |
| After post-optimisation | 124.5k | **179.9k** (v11) |
| Gain of post-optimisation | −18.4k (−13%) over 4 weeks, hundreds of cores | −8.2k (−4.4%) in 45 minutes |

So roughly **41k of the 55k gap exists before any local search**, and the remaining 14k is the difference between
their post-optimisers and ours (most of it earned in the first days: 142.9k → 132k took four days).

### 2.2 Per-puzzle comparison (measured here: v11 against the 124,833 public lengths)

| Public length | Puzzles | Public | Ours v11 | Ours / public | Public per target | Ours per target |
|---|---:|---:|---:|---:|---:|---:|
| < 20 | 24 | 197 | 216 | 1.10 | 2.10 | 2.30 |
| 20–59 | 112 | 3,306 | 3,981 | 1.20 | 3.05 | 3.68 |
| 60–99 | 185 | 16,181 | 21,354 | 1.32 | 3.08 | 4.06 |
| 100–149 | 337 | 39,350 | 57,327 | 1.46 | 3.87 | 5.63 |
| 150–199 | 212 | 36,657 | 52,466 | 1.43 | 5.79 | 8.28 |
| 200+ | 130 | 29,142 | 44,540 | 1.53 | 7.37 | 11.26 |

| Mean target size | Puzzles | Public | Ours v11 | Ours / public |
|---|---:|---:|---:|---:|
| < 10 bits | 16 | 57 | 57 | 1.00 |
| 10–19 | 110 | 4,574 | 5,509 | 1.20 |
| 20–29 | 232 | 19,397 | 25,398 | 1.31 |
| 30–39 | 291 | 37,888 | 52,680 | 1.39 |
| 40–49 | 231 | 36,699 | 55,627 | 1.52 |
| 50+ | 120 | 26,218 | 40,613 | 1.55 |

- We match the public length on 17 puzzles and beat it on none. Median ratio 1.38; worst 2.03 (scored_0364: 233
  against 115).
- The ratio grows with target size and is present in every bucket: there is no single weak family to fix. The
  puzzles of 100+ public instructions carry 49k of the 55k gap.
- Scored puzzles have no family label, so a per-family table would need a classifier; the size table above is the
  honest version of it (`independent` ≈ the 40+ bit rows, `multiplicative` ≈ the 20–39 bit rows).

### 2.3 Structure of the programs (measured here)

| | Public 124.8k | Ours v11 |
|---|---:|---:|
| Helper (non-target) values per target | **3.64** | **5.69** |
| Helpers used exactly once | **42%** | **63%** |
| Helpers used 2 / 3 / 4 / 5+ times | 27 / 14 / 8 / 9% | 18 / 7 / 4 / 9% |
| Targets built with another target as an operand | 7.7% | 18.9% |
| Targets later used as an operand | 21.8% | 34.9% |
| Operator mix + / − / × / ÷ | 34 / 31 / 32 / 2.5% | 41 / 24 / 34 / 1.5% |
| Mean DAG depth | 21.7 | 23.4 |
| Helpers below 2^16 | 29,155 | 45,478 |

Reading: our programs are **private chains hung on other targets**; theirs are **shared mid-size helpers**. Our
backward-demand policy builds big targets *from each other* (19% of targets) and then pays a private radix chain
for each quotient and remainder (63% of helpers have one user). Public programs spend 2 fewer helpers per target
and reuse 58% of them. Caveat: the public file is post-LNS, so these numbers mix construction and polish.

### 2.4 Specific differences

| # | They have | We have | Where it bites |
|---|---|---|---|
| 1 | **Leaves = all useful values ever built** (72–88, or a 128-register plan), independent of the register file | `Planner(S)` with S = the ≤ 48 values in the LRU `Machine`; `mitm_fast` pool frozen at 40 | every target: fewer 1- and 2-step hits; the largest documented step (165.5k → 150.7k) |
| 2 | **Exact 2-step dictionary** of the leaves (10^5–10^6 values, hashed and sorted) used as the terminal set and for nearest-neighbour residuals | Planner prices by `0 in S, 1 in P, else ~log n / log max S` (a heuristic); exact F2/F3 only in `mitm_*` | residuals are closed exactly 2 steps early; "small leaves first" keeps small residuals in the dictionary |
| 3 | **Backward beam over quotient/remainder reductions** with rank `cost + α·log2(residual)`, width 10–30 | beam 3, budget 300–1000 over `a·q + r` recursion on q *and* r | theirs is a single chain per target (one residual), cheap to search widely |
| 4 | **Scaffold**: powers of two by squaring and odd constants, early squares on single-start puzzles | built on demand | the "first target costs 22" tax; ≈ 21k instructions in public programs, more in ours |
| 5 | **Allocator separate from planning**: Belady / cost-aware eviction with rebuild, creation-order schedule, order annealing | LRU inside the planner; `realise` rejects a plan wider than 48 | lets (1) work; our R&R loses moves on wide programs (noted in path_relinking.md §8) |
| 6 | **Cheapest target first + lookahead** `own + 0.4 × remaining`; portfolios of target orders | cheapest-next (v2), P5 order search over Planner prices | −3% to −4% each in their tables |
| 7 | **LNS on the value set with exact regrow and plateau walk** (accept equal, small uphill, reset) at 10^4–10^5 moves/s in C++ | `replan_pass`: one value, largest first, heuristic Planner, strict improvement, ≤ 4 passes, ≈ 1–10 moves/s | 142.9k → 124.5k in public; our −4.4% |
| 8 | **Recombination by CP-SAT / MILP** over the union of recipes of many programs plus all one-operation relations among their values | path relinking between two programs (hill-shaped paths, ≈ 0.1–0.2%) | 438 of konbu17's final programs; works because their pool shares structure |
| 9 | **Joint destroy** (helper + all consumers, 2–3 targets) and **deeper exact repair** (near-miss `X·Y ± R`, (2,2) split, Horner chain, 6–7 deep) | single-value cone | the last few thousand |
| 10 | Compute: 20–32 cores for weeks, a GPU, C++ | 4 cores, Python/numba, one day | all of the above |

What we have that they do not describe: the backward demand-set search (`bd_*`), the learned cost model, the
pulse-style order search. None of it shows up as an advantage on any size bucket.

## 3. Ranked plan: ideas to borrow

Gains are estimates for the scored total, anchored on the public ablations and on section 4; they are not
additive without care.

| Rank | Idea (their source) | Replaces / extends in our code | Expected gain | Effort |
|---:|---|---|---|---|
| 1 | **Value-set LNS: private-cone cut, exact ≤ 3-new-value regrow over all pair results, plateau + small uphill acceptance, reset** (Barbarich, elfopt, triwalk) | replaces `path_relinking.replan_pass` / `descend`; `scripts/improve.py` calls it instead | see §4; the public ladder gives −13% from 143k; from our 180k, where programs are far from locally tight, more | PoC exists (`value_lns.py`). 1–2 days for a numba/C++ inner loop (target 10^4 moves/s) |
| 2 | **Dictionary beam constructor with wide leaves**: leaves = starts + scaffold + targets + recent + small values (72–88), exact 2-step dictionary, backward `q·a ± r` beam ranked by `cost + 0.18·log2(residual)`; choose among near-best recipes by distinct new values | new policy next to `mitm_fast` (reuse its numba level sets as the dictionary); replaces `Planner` in the forward part of `bd_*` | their single setting: 174k; with order portfolio 164k. For us: 188k → ≈ 165–170k before LNS | 2–3 days (numba) |
| 3 | **Virtual registers + squeeze**: plan with 96–128 registers, then allocate into 48 (exact last-use schedule, else Belady with rebuild, then order search) | `virtual_registers.py` (PoC) wraps any policy; `Machine` already reads `puzzle.registers`; extends `realise` | their step: −9% (165.5k → 150.7k). §4.2: −18% on `cheapest_next` | 0.5 day to wire into `scripts/solve.py`; 1 day for an order annealer |
| 4 | **Lookahead and order portfolio**: 6–8 cheapest candidates, keep min `own + 0.4 × remaining`; six target orders per puzzle | extends `cheapest_next` / P5 once (2) exists | −3% (orders), −3% (lookahead) | 1 day |
| 5 | **Scaffold**: powers of two by squaring, small odd constants, squares on single-start puzzles; values already held are free leaves | pre-pass in the new constructor | −1% to −2%, concentrated in the first target | 0.5 day |
| 6 | **Recipe recombination by CP-SAT** over the union of all our programs' values and every one-operation relation among them, lazy cycle cuts | replaces `relink`; `closure`/`realise` reused | −2% to −3% below 150 instructions once the pool shares structure (after 1–3) | 2 days; needs OR-tools |
| 7 | **Deeper regrow shapes**: near-miss `T = X·Y ± R` with Y a sorted neighbour of T/X; Horner chain `((s∘c)∘b)∘a`; joint destroy of a helper with all its consumers | new cases in `value_lns.regrow` | −1% to −2% | 1–2 days |
| 8 | **Multi-lineage polishing and fresh restarts**: run (1) on several different programs per puzzle (within 8% of the best, < 70% shared values), restart often | extends `improve`'s pool logic | −0.5% to −1% | 0.5 day |

**Order of work.** (1) first: it is written and is the only change measured to beat v11. (3) alongside: half a
day, and it feeds (1) with different lineages. Then (2), which is where the remaining 20–30k sits.

**What is realistic.** "100×" cannot mean the score: the proven lower bound is 29.7k and the best anyone has is
119.8k, so the whole remaining headroom from 180k is at most ≈ 1.5×. Read as "reach the top":

- **≈ 170k** is supported by measurement (ideas 1 + 3, Python, 8 puzzles). **155–165k** in a few days is a
  projection that needs a compiled LNS loop.
- **145–150k** needs idea 2 as well (a constructor of the 146k class) and a compiled inner loop.
- **≈ 132k** needs recombination and tens of core-days of LNS; it is where the public frontier stood after four
  days of many teams.
- **124k** took the community four weeks, 200+ merged sources, weeks of 20–32-core runs and a GPU. On 4 shared
  cores with Python it is not a realistic target without merging public programs, which is excluded here.
- **Beating 119.8k** is not realistic; the first-place method is not public and nothing read here explains the
  4.6k between it and the public frontier.

## 4. Proofs of concept

Two new files, no existing file changed: `src/santa/value_lns.py` (idea 1) and `src/santa/virtual_registers.py`
(idea 3). Sample: `scored_0037, 0073, 0173, 0273, 0337, 0437, 0673, 0737` (the ids ending in 37 / 73 with a v11
length of at least 100; none was used to design `path_relinking`). One process, niced, on a machine whose 4 cores
were busy, so the time-limited numbers are pessimistic. Every program was checked with
`santa.verify.check_program` on the real 48-register puzzle. "Public" is the length in the 124,833 file, for
reference only.

### 4.1 Value-set LNS against our current post-optimiser, both starting from v11

| Puzzle | Public | v11 | `path_relinking.improve` again (60 s limit) | `value_lns.improve` (60 s) | LNS moves / accepted / unschedulable |
|---|---:|---:|---:|---:|---|
| scored_0037 | 187 | 244 | 241 | **234** | 3,074 / 856 / 34 |
| scored_0073 | 108 | 141 | 141 | **133** | 14,295 / 5,090 / 0 |
| scored_0173 | 166 | 240 | 240 | **235** | 3,175 / 820 / 61 |
| scored_0273 | 166 | 227 | 225 | **223** | 4,010 / 1,149 / 52 |
| scored_0337 | 107 | 143 | 143 | **134** | 12,571 / 4,471 / 0 |
| scored_0437 | 121 | 204 | 202 | **186** | 6,502 / 1,909 / 52 |
| scored_0673 | 152 | 194 | 194 | **189** | 6,229 / 1,813 / 20 |
| scored_0737 | 100 | 127 | 127 | **121** | 20,995 / 7,842 / 0 |
| **Total** | 1,107 | 1,520 | 1,513 (−0.5%) | **1,455 (−4.3%)** | |

- `improve` stops by itself after 1–14 s: v11 is already its local optimum. The LNS is still improving at 60 s.
- 99% of accepted moves are equal-length (plateau) moves; the gains come out of that walk, as the public authors
  say.
- Speed is 50–350 moves/s in Python + numpy; the public C++ engines run 100–1,000× more moves. The 200+ programs
  get only ≈ 3,000 moves in 60 s and gain least, so the −4.3% is a floor for this operator, not its level.

### 4.2 Virtual registers on a forward policy (`cheapest_next`, budget 300 / 100)

| Puzzle | 48 registers | plan 72 → 48 | plan 96 → 48 | plan 128 → 48 | LNS 30 s on the 48 plan | LNS 30 s on the 96 plan |
|---|---:|---:|---:|---:|---:|---:|
| scored_0037 | 328 | 303 | 288 | 269 | 305 | 281 |
| scored_0073 | 173 | 159 | 152 | 146 | 153 | 134 |
| scored_0173 | 325 | 298 | 276 | 260 | 292 | 260 |
| scored_0273 | 297 | 285 | 253 | 245 | 268 | 243 |
| scored_0337 | 179 | 152 | 145 | 142 | 142 | 135 |
| scored_0437 | 297 | 299 | 249 | 244 | 249 | 231 |
| scored_0673 | 254 | 227 | 215 | 205 | 211 | 205 |
| scored_0737 | 168 | 150 | 144 | 140 | 128 | 132 |
| **Total** | 2,021 | 1,873 (−7.3%) | 1,722 (−14.8%) | **1,651 (−18.3%)** | 1,748 | 1,621 |

- All 24 virtual plans were scheduled into 48 registers by the exact last-use scheduler (`realise`) with **zero
  rebuilds**: the extra registers are used as a memory of potential operands, not as live width. This reproduces
  konbu17's observation. The gain is twice his −9%; a likely reason (not tested) is that our Planner is weaker
  with few leaves.
- It costs no time (0.4–1.6 s per puzzle either way) and has not saturated at 128.
- `cheapest_next` is our weakest policy, run here at reduced budget: its 128-register plans (1,651) are still
  above v10 (1,621) and v11 (1,520) on these puzzles.
- The gain is **sub-additive with the LNS**: −14.8% before LNS (2,021 → 1,722 at 96 registers), −7.3% after 30 s
  of it (1,748 → 1,621).

**Same test on a stronger forward policy, `learned_v2`** (registry settings), against the portfolio:

| Puzzle | v10 (portfolio) | v11 | `learned_v2`, 48 | `learned_v2`, plan 128 → 48 | + LNS 60 s | v11 + LNS 60 s (§4.1) |
|---|---:|---:|---:|---:|---:|---:|
| scored_0037 | 254 | 244 | 319 | 259 | 251 | 234 |
| scored_0073 | 149 | 141 | 175 | 145 | 140 | 133 |
| scored_0173 | 257 | 240 | 296 | 246 | 239 | 235 |
| scored_0273 | 245 | 227 | 287 | 256 (Belady, 1 of 8 not an exact fit) | 218 | 223 |
| scored_0337 | 150 | 143 | 169 | 144 | 131 | 134 |
| scored_0437 | 222 | 204 | 265 | 217 | 213 | 186 |
| scored_0673 | 209 | 194 | 226 | 199 | 192 | 189 |
| scored_0737 | 135 | 127 | 152 | 130 | 120 | 121 |
| **Total** | 1,621 | 1,520 | 1,889 | **1,596 (−15.5%)** | 1,504 | **1,455** |

- One policy at 128 virtual registers (2–9 s per puzzle) beats the whole v10 portfolio by 1.5% on these puzzles,
  and with 60 s of LNS it beats v11 by 1.1%. It does **not** beat v11 + LNS (1,455), though it wins 3 of 8
  puzzles, so the two starts are complementary and the per-puzzle best of both is 1,444.
- **It does not transfer to `bd_search` as is.** With `cap` raised alongside the registers its plans get 12%
  shorter (1,747 → 1,539 on the same puzzles) but hold 60–73 values *live*, and the Belady fallback then
  thrashes (243 → 553–698 instructions on scored_0037). For `bd_*`, raise the registers only for the forward /
  residual Planner and keep `cap` ≤ 44, or add a width-minimising scheduler first.

### 4.3 What the two results say together

- The construction gap is confirmed as a *leaf-set* problem: giving the same Planner 128 remembered values
  instead of 48 is worth −18%.
- The post-optimisation gap is confirmed as an *acceptance and repair* problem: same representation as our R&R,
  exact pair-table repair plus plateau moves, −4.3% where R&R finds −0.5%.
- Neither closes the gap alone, and they overlap. What the 8 puzzles support (single seed, loaded machine):
  v11 + Python LNS ≈ −4% (≈ 172k if it holds on all 1,000); adding virtual-register starts as extra lineages
  ≈ −5% (per-puzzle best 1,444 of 1,520). Anything beyond that is a projection: a compiled LNS and virtual
  registers inside the strong constructors could plausibly reach 155–165k. Getting below 145k needs the
  dictionary beam (idea 2).

### 4.4 Recommended next step

Step 2 below is the only change measured to beat v11, so it goes first; step 1 is cheap and adds lineages.

1. Wire `virtual_registers.plan_virtual` into `scripts/solve.py` for `v2_cheapest_next`, `learned_v2`,
   `p5_pulse_order` and `p6` at R = 96, 128, 192 and keep the per-puzzle best (half a day; on 8 puzzles `learned_v2` at 128 already edges out the v10 portfolio, 1,596 against 1,621;
   the full run is needed to confirm).
2. Run `value_lns.improve` from `scripts/improve.py` after `path_relinking.improve`, on v11 and on the step-1
   programs (measured −4.3% at 60 s per puzzle in Python, about 17 h single-core for 1,000 puzzles; more is
   expected once the move loop is compiled, not measured).
3. Then build the dictionary beam constructor.
