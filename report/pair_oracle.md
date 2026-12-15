# Pair oracle: a learned map from operand pairs to useful values

Date: 2026-12-15. Code: `src/santa/pair_oracle.py` (new; nothing registered in `policies.py`).
Scratch scripts and logs: `/tmp/claude-0/s/919499637705/scratchpad/pairs/` (`base.py`, `ceil.py`, `harvest.py`, `fit.py`, `ev.py`, `pacc.py`, `scored.py`, `p5test.py`).
All programs were verified with `santa.verify.check_program`; there were 0 invalid programs. Times are `process_time` CPU seconds per puzzle, measured with one process on a loaded 4-core machine. The exception is v2's 1.21 s on the evaluation set, which is wall-clock from `base.py`; the like-for-like CPU pair is v2 1.22 against learned 2.88 s/puzzle on the scored sample (§3.4).

## 1. Summary

- **Best variant: `learned_v2`.** It is v2 with the Planner's hand-written candidate-ranking heuristic `h(m)` replaced by a 7-weight linear cost model.
  - The model is trained on realised Planner costs of search nodes from other practice puzzles.
  - The model's features describe how a value relates to the register set: its relative size, its distance to the nearest register value, and whether it is divisible by a register value.
- **Held-out practice result** (every 4th puzzle, 50 puzzles): **12,364 → 11,256 (−9.0%)** at 2.65 s/puzzle, about 2.3× v2's CPU.
  - At about the same CPU cost, widening v2's beam only reaches −3.7%.
  - A beam of 10 (budget ×10, CPU ×10) gives about the same gain on the dev slice.
- **Scored puzzles** (25-puzzle sample, no families needed): v2 7,061 → 6,543 (−7.3%). That is better than the whole v4 portfolio (6,822).
  - min(v4, learned) = 6,528, which is −4.3% against v4 (n = 25).
- **Inside P5**, swapping in the learned Planner gives 2,876 → 2,737 (−4.8% against base P5, 13 puzzles). Against learned v2 on the same puzzles (2,791), the order search now adds only −1.9%, compared with −4.5% over plain v2. The two gains overlap, so they only partly stack.
- The literal idea does not transfer, as the user's brief anticipated. A raw map (a, b, op) → value cannot carry over between puzzles, and within one puzzle it adds almost nothing:
  - Building P is 1.2% of CPU, so keeping it across rounds cannot save much. In addition, LRU eviction happens in most rounds (262 of 368 rounds on 13 puzzles), so the incremental map has to be rebuilt most of the time anyway.
  - A per-target plan cache gains −0.4%.
- **What does transfer is the abstracted map.** It records which relations between a value and the current registers make it cheap.

## 2. Design

### 2.1 Within-puzzle memory (variant a)
- `IncrementalP`: the one-step map P = {a op b} is kept across rounds and extended only with pairs that involve values new to S. It is rebuilt if a value was evicted, which happened in 262 of 368 rounds (`P[0::16]`): once the 48 registers fill up, LRU eviction is the norm.
- Plan cache: the best plan ever found for each remaining target is re-priced against the current S with `live_cost`, which treats inner nodes already in S as free and is invalid if a leaf is gone. The cheaper of the cached and fresh plans wins.

### 2.2 Learned cost model (variants b + c)
- **Label.** For each node n that `Planner._search` expands while it still has budget, the label is the realised cost of n.
  - `RecordingPlanner` collects these labels during v2 runs with beam 6 and budget 3,000, sampling 3% of nodes.
  - This gave 279k rows from practice slices `P[2::4]` and `P[3::4]`.
  - The model was fitted on `P[2::4]` only. Prediction accuracy was measured on `P[3::4]`, the variant was chosen on `P[1::4]` (25 puzzles), and the 50 evaluation puzzles `P[0::4]` were run once per final variant.
- **Features.** They are scale-free and do not use the family, because `puzzles.csv` has no family column:

| feature | meaning | weight |
|---|---|---:|
| one | constant | 3.18 |
| rel | log2(m) / log2(max S), which is what h uses | 2.68 |
| rel² | | −0.08 |
| near | log2(distance from m to the nearest value in S) / log2(m): 0 means m is next to a register value | **+1.72** |
| div | log2(largest s in S dividing m) / log2(m) | **−1.52** |
| logS | log2(\|S\|) | −0.73 |
| lbase | log2(max S) / 64 | 2.82 |

- The prediction is `ĥ(m) = max(2, w·f)` for m ∉ S ∪ P; values in S cost 0 and values in P cost 1, as in `h`.
- It is used as `FastPlanner.h`, which ranks candidates inside the beam. It never changes the plan grammar, so every plan it returns is still a valid Planner plan.
- `pricing="model"` is variant c: rank the remaining targets by ĥ and plan only the top k with the real Planner. One-step targets are still detected exactly.

### 2.3 What was learned (the abstract "pair map")
- The original `h = 1.5 + 2·rel` ignores everything except magnitude.
- The fitted model adds two pair relations, which is the abstracted form of "a and b generate useful values":
  - **additive closeness:** m ≈ s ± d with small d. If m is far from every register value, it costs about 1.7 more instructions.
  - **multiplicative closeness:** m = s·q with large s, which makes m about 1.5 instructions cheaper.
- A richer register set is cheaper per bit (logS < 0), and the floor is about 1 instruction higher than h assumed.
- Mining v4's 230,777 instructions by operand role shows the same picture.
  - Instructions that combine two intermediates make up 54% of all instructions (II→I, as + 22%, − 17%, × 11%).
  - Multiplying by a small constant or a start value is 15%. Targets are operands in only about 8%.
  - Of 202k non-target intermediates, 43% are reused at least twice.
  - These are base rates of the radix grammar, not a usefulness signal, so they were not used as a prior.

## 3. Results

### 3.1 Held-out evaluation: 50 puzzles, `P[0::4]`

| variant | total | Δ vs v2 | independent | mixed | shared | multiplicative | tiny | s/puzzle |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v2 | 12,364 | | 3,067 | 4,225 | 3,306 | 1,760 | 6 | 1.21 (wall) |
| v2, beam 6 / budget 3,000 | 11,903 | −3.7% | 2,951 | 4,013 | 3,174 | 1,759 | 6 | 3.67 |
| learned ĥ, rel only (recalibrated h) | 11,867 | −4.0% | 2,921 | 4,108 | 3,112 | 1,720 | 6 | 1.39 |
| **learned ĥ, all features** | **11,256** | **−9.0%** | 2,763 (−9.9%) | 3,836 (−9.2%) | 2,948 (−10.8%) | 1,703 (−3.2%) | 6 | 2.65 |
| min(v2, learned all) | 11,250 | −9.0% | | | | | | |

### 3.2 Dev slice: `P[1::4]`, first 25 puzzles (used for variant selection)

| variant | total | s/puzzle | note |
|---|---:|---:|---|
| v2 | 6,832 | 1.05 | |
| v2 + IncrementalP | 6,868 | 1.23 | same P content, different witness order; this ±0.5% is the noise floor |
| + plan cache (a) | 6,840 | 1.20 | 955 cache wins, −0.4% against IncrementalP |
| beam 6 / budget 3,000 | 6,348 | 3.0 | −7.1% |
| beam 10 / budget 10,000 | 6,139 | 10.6 | −10.1%, the "wider search" ceiling |
| learned, rel only | 6,397 | 1.41 | −6.4% |
| learned, rel + near | 6,841 | 4.0* | ±0; features interact (*time measured before the `_fast` speed-up) |
| learned, all | **6,111** | 3.67 | −10.6%, matching beam 10 at a third of the CPU |
| learned, all, divisor test limited to the 12 nearest S values | 6,354 | 2.61 | definition differs from training: −7.0% |
| learned, all, refitted on slice `P[3::4]` instead of `P[2::4]` | 6,329 | 2.67 | −7.4%: the weights matter |
| learned + model pricing, top 3 (c) | 6,401 | 1.76 | |
| learned + model pricing, top 6 (c) | 6,295 | 1.91 | half the CPU of full pricing, +3% instructions |

### 3.3 Prediction accuracy
- **Node cost, held-out slice `P[3::4]`** (133k nodes, labels mostly 2–4):
  - Spearman rank correlation rises from 0.19 for `h` (affine-calibrated) to **0.53** for ĥ.
  - MAE falls from 0.83 to 0.67.
  - MAE by family, h → ĥ: independent 0.88 → 0.79, mixed 0.76 → 0.70, shared 0.75 → 0.60, multiplicative 1.01 → 0.59.
- **Target pricing (c)**, measured on 249 rounds of 12 dev puzzles with no 1-step target and more than 6 targets left:
  - The per-round Spearman between ĥ and the Planner price is 0.64.
  - ĥ's top-1 pick is the true cheapest 46% of the time. The cheapest is in ĥ's top 3 75% of the time and in its top 6 87% of the time.
  - The mean regret when only the top 3 are planned is 0.49 instructions.
  - Absolute MAE on whole targets is large (8.7, against 10.2 for h). The model was trained on small residual nodes and is not calibrated for 30–60-bit targets. Its ranking is useful; its absolute values are not.

### 3.4 Transfer checks
- **Scored puzzles** (`puzzles.csv[7::40]`, 25 puzzles): v2 7,061, learned 6,543 (−7.3%), v4 portfolio 6,822, min(v4, learned) 6,528 (−4.3% against v4). CPU: 1.22 → 2.88 s/puzzle. The practice-trained model transfers to the scored distribution.
- **P5 with the learned Planner**, monkey-patched (`P[0::16]`, 13 puzzles, 8 s limit, wall-clock bound under load, so indicative only):

| run | total |
|---|---:|
| P5 | 2,876 |
| P5 + learned | 2,737 (−4.8%) |
| v2 on the same puzzles | 3,013 |
| learned v2 on the same puzzles | 2,791 |

## 4. Why it transfers, and where it does not
- **Raw pairs never repeat across puzzles, but the relation of a value to the register set does.** "Is it within a few bits of a register value?", "Is it a multiple of one?" and "How big is it relative to the radix?" look the same in every puzzle. A 7-weight model learns them from about 145k labelled nodes.
- **The gain comes from ranking, not from new plan shapes.**
  - Beam 3 keeps only 3 of about 100 candidates per node, so ranking quality decides the result. Widening the beam to 10 recovers the same −10%.
  - `h` misranks in two ways:
    - Its additive floor is too low (1.5 against about 2.5), so it overvalues decompositions with many non-P parts. The rel-only recalibration alone gives −4 to −6%.
    - It cannot see that a residual is "next to" or "a multiple of" a register value. *Hypothesis:* the near and div features account for the rest. Better node-cost prediction does not reliably give shorter programs: rel + near predicts better than rel alone (Spearman 0.42 against 0.19) but gives longer programs on dev (6,841 against 6,397).
- **Multiplicative puzzles gain least (−3%).** Their plans are already short and dominated by exact products, which P and two_step find exactly.
- **Sensitivity:**
  - Dropping or redefining one feature moves dev results by several percent: rel + near gave ±0, and the 12-value divisor test gave −7% instead of −10.6%.
  - Refitting the same features on the other training slice gave −7.4% instead of −10.6% on dev. The weights therefore have to be **selected on program length**, not on regression error. `DEFAULT_W` is the selected weight vector.
  - The selected `DEFAULT_W` was consistent across 3 independent samples (dev −10.6%, held-out eval −9.0%, scored −7.3%), so it is not noise. Noise from witness order alone is about ±0.5%.
- **What does not help:** the literal persistent pair map (P build is 1.2% of CPU, and eviction forces most rebuilds anyway) and the plan cache (−0.4%).

## 5. Next steps, with estimated gains

| step | estimated gain | basis |
|---|---|---|
| Register `learned_v2` in `policies.py` and make every Planner user (P5, P3, P4, P6, completion) take the learned `h` | −4 to −5% on the scored total, about 221k against 230,777 (extrapolated from n = 25) | scored sample min(v4, learned) −4.3%; P5 + learned −4.8% against P5 |
| Refit on more data and add features (residual mod small S values, nearest-value ratio for products, op-kind bias per candidate). Select every new weight vector on dev program length, then re-validate on held-out data, because regression error is a poor proxy | 0–3% more | node Spearman is still 0.53; refits move dev ±3%; beam 10 + learned is untested |
| Learning to rank candidates directly, using beam-10 winners as labels instead of node costs | 1–2% | node-cost regression is only a proxy for ranking |
| Speed up `_fast`: the divisor loop is half its time; use a numpy or C feature kernel | CPU ×0.6, letting P5 use more search in the same time | profile: `_fast` is 50% of time |
| Model-priced cheapest-next (c) inside P5 children | CPU ×0.5 for pricing, at about +2% length per greedy run; worth it only if P5 converts the time into search | dev: top 6 gives 6,295 against 6,111 |
| Use the same pair relations to choose the pool of values for the tree-split oracle (exactness_analysis §3.2.1) | untested; the only route to new plan shapes | |
