# Difference-Aware Retrieval Policies (DARP) for imitation learning: fit, plan and a feasibility test

Date: 2026-12-16. No existing file was changed. Scratch scripts, logs and data are in
`/tmp/claude-0/s/919499637705/scratchpad/darp/`:
- `label.py`: harvests labelled decisions;
- `evalrank.py`: runs the offline ranking test;
- `train.pkl` and `eval.pkl`: the labelled decisions;
- `evalrank.log`: the test output.

Tags follow the repo convention: **[measured]** means run in this session, **[search]** means confirmed by
web-search result snippets, **[not verified]** means recalled or inferred and not checked.

## 0. Verdict (short)

**DARP fits the problem poorly as a construction policy, and it is not where the remaining gap is.** A learned
ranker is still worth improving, but the evidence says DARP's specific ingredients (retrieval plus difference
vectors) add little over a plain feature-based ranker here.

The reasons:

1. **Exact labels exist only where no policy is needed.**
   - We can label optimally where residuals cost ≤ 3 (BudgetTable), and on tiny puzzles.
   - In those regimes the exact oracle can simply be *run* at inference time, because it is cheap. Imitating it adds nothing.
   - Where a policy would matter (40–60-bit targets on independent and mixed puzzles), no exact expert exists. `exactness_analysis.md` finds no chain plan of cost ≤ 5 for 15 of 15 independent targets.
2. **Short-horizon decisions are already ranked almost perfectly** **[measured, §5]**.
   - On held-out decisions whose exact best cost is 3 (n = 299) or 4 (n = 178), the current Planner `h` keeps a verified-best first step in its beam of 3 in 95.0% and 97.2% of cases.
   - No learned ranker, DARP-style included, beats that on top-3.
   - Where the best cost is ≥ 5, the labels stop being informative: 89–94% of every ranker's top-1 picks have residuals that cannot be labelled.
   - *Inference, not measured:* `learned_v2`'s −9% gain came mostly from these long-horizon nodes.
   - The test is limited by its ceiling. It shows there is no headroom in the regime we can label. It does not show that DARP loses to a linear ranker in general, and our difference model g is linear, not the paper's network.
3. **DARP's motivating failure mode is mostly absent.**
   - DARP targets compounding error from covariate shift in continuous control. It does this by smoothing the policy locally over a k-NN graph of expert states.
   - Our "policy" sits inside a search with an exact verifier, a beam and a portfolio. A bad ranking decision costs instructions; it does not drive the system into an unrecoverable state.
   - Our features are partly discrete: divisibility, membership in S or P. Small differences in value can flip the optimal action, so the smoothness assumption is weak.
4. **The repo's own evidence says ranking quality is a weak proxy for program length.**
   - In `pair_oracle.md`, rel + near predicted node cost better (Spearman 0.42 against 0.19) but gave *longer* programs. Weights had to be selected on program length.
   - `public_notebooks.md` puts about 40k of the 55k gap to the public score in *construction* (wide leaves, virtual registers, dictionary beam) and value-set LNS, not in ranking.

**What is worth taking from the idea:**
- **DAgger-style relabelling with a slow expert that is stronger than the student**, applied to states visited by the fast policy. Candidate experts: beam 10 *with ĥ*, `mitm_fast` level sets, or LNS-improved programs. Beam 10 with hand `h` (dev 6,139) is *not* stronger than `learned_v2` (6,111). **[not verified]** Do this for the *existing* linear ranker in `pair_oracle.py`, trained with a ranking loss.
- **Retrieval of whole sub-programs** (§4.4). Its value would come from reuse, not from a better policy.

## 1. Literature

### 1.1 DARP: verified citation
Quinn Pfeifer, Ethan Pronovost, Paarth Shah, Khimya Khetarpal, Siddhartha Srinivasa, Abhishek Gupta.
*Difference-Aware Retrieval Policies for Imitation Learning.* ICLR 2026, arXiv:2606.09758 (June 2026).
**[search]**

The paper is dated 2026, not 2024–25 as first guessed. Sources:
- https://arxiv.org/abs/2606.09758
- https://proceedings.iclr.cc/paper_files/paper/2026/hash/8c2ecd140ebe227a531edc9a0c3b69d4-Abstract-Conference.html
- https://weirdlabuw.github.io/darp-site

The full text could not be opened: arxiv.org and huggingface.co do not resolve in this session's network, and would need to be allowed. Everything below is therefore at abstract and snippet level.

**Method** **[search]**
- **Semi-parametric.** DARP does not learn one global map from state to action. For a query state s_q it retrieves the k nearest expert states s_j from the demonstrations.
- **Per-neighbour prediction.** For each neighbour, a learned network predicts an action from (s_j, a_j, Δ_j). The difference vector is Δ_j = s_j − s_q.
- **Aggregation.** The per-neighbour predictions are combined with a permutation-invariant aggregator, by default an average. The project page mentions Deep Sets or Set Transformers for multimodal actions.
- **Theory.** The aggregation is presented as a fixed low-pass (Laplacian) spectral filter on the k-NN graph of expert states. It suppresses high-frequency variance and adapts to local density.
- **Why it helps.** Difference vectors to the nearest neighbours stay in-distribution even when the agent drifts off the demonstrations, so the policy can recover.

**Problems addressed** **[search]**
- Compounding error and covariate shift in behaviour cloning (BC).
- Unstable, high-variance BC outputs in out-of-distribution regions.
- It needs no extra data collection, no online expert and no task knowledge beyond what BC needs.

**Results**
- 15–46% gains over BC across MuJoCo, Robosuite and RoboCasa, including image features and real-robot manipulation, where it is reported to improve on diffusion policies. **[search]**
- Ablations credit both the difference vectors and the aggregation. **[search, secondary review site]**

**Not verified**
- The value of k, the embedding and metric used for retrieval, and how neighbours are paired during training (for example, whether the query's own demonstration is excluded).
- Per-task numbers. A snippet gives Hopper at about 3,546 against BC at about 2,314 and Ant at about 4,383 against about 2,376; I could not check these.
- An "up to 200%" figure from social posts, which is promotional.
- Whether VINN or other kNN baselines are compared.

### 1.2 Alternatives
- **Behaviour cloning (BC).** Supervised learning of state → action. `learned_v2` is BC in spirit, a 7-weight regression of node cost. It suffers compounding error only if the states the policy visits differ from those it was trained on.
- **DAgger.** Ross, Gordon & Bagnell, AISTATS 2011, PMLR 15:627–635. **[search]**
  - It runs the learner's policy, queries the expert on the states the learner *visits*, aggregates the data and retrains. It is a no-regret reduction, and it fixes covariate shift directly.
  - Here the "expert query" is cheap: run a slow search from any state. That makes DAgger the natural remedy, and stronger than DARP's architectural smoothing.
- **Learning to branch.**
  - Khalil et al., AAAI 2016, learn a ranking function that imitates strong branching, *per instance and on the fly*, inside branch-and-bound. **[search]**
  - Gasse et al., NeurIPS 2019, imitate strong branching with a GCNN over the bipartite variable–constraint graph, and generalise to larger instances. **[search]**
  - **These are the closest analogue to our setting.** A slow, exact-ish scorer (strong branching ↔ deep Planner or BudgetTable) is distilled into a fast ranker that orders candidates inside a search. Khalil's lesson, learning to *rank* rather than to regress, and doing it per instance, transfers directly.
- **Retrieval-augmented planning.** This means reusing stored plan fragments, as in case-based planning. The closest thing we already do is reuse values across targets (hubs, virtual registers, value-set LNS). Retrieval of concrete sub-programs is only useful when the same numbers recur, which happens within a puzzle but not across puzzles.

## 2. Problem and assets: where a policy could plug in

| Decision | Current mechanism | Exact expert available? |
|---|---|---|
| First-step decomposition of a node n (`a·q + r`, `a·(q+1) − s`, `a ± d`, dbl, inc) | `Planner.h` / learned ĥ ranks about 40 candidates, beam 3 | Only when all residuals cost ≤ 3 (BudgetTable K = 3). **[measured: about 20k such decisions/h end-to-end on 1 core]** |
| Which target to build next | cheapest-next pricing (v2), P5 order search | No (M2 is Held–Karp-hard, `exactness_analysis.md` §3.6) |
| Backward demand step (which u for `v = u·q ± r`) | bd_search heuristics, 13 configs | No |
| Value-set LNS move (which value to cut, how to regrow) | random cut; regrow searches ≤ 3 new values (exhaustive at b ≤ 1, sampled at b ≥ 2) | Partly: regrow is exhaustive only at b ≤ 1 |
| Column-generation pricing | tree-sum heuristic | No; exact pricing is the original problem |
| Whole puzzle | portfolio + LNS | Only tiny puzzles (limit ≤ 48: BFS, already optimal) |

## 3. Plan (if pursued anyway)

### 3.1 Expert data

| Source | Optimality | Measured / estimated throughput, 1 core |
|---|---|---|
| Node decisions with all residuals ≤ 3 (BudgetTable K = 3), states from `learned_v2` runs | exact within the Planner grammar and the sum-of-children cost model | **[measured]** 674 decisions (25.5k labelled candidates) in 119 s end-to-end, including the `learned_v2` runs that generate the states: about 20k decisions/h and 770k candidate labels/h on 1 core. Scaling to 4 cores is untested |
| Cheapest decomposition of one target given S via MITM level sets F0–F3 (`mitm_fast`) | exact ≤ 4; upper bound at 5–7 | about 0.5–1.3 s/query after a 7–37 s F3 build per state, so about 3–5k labels/h/core **[not verified; from exactness_analysis.md timings]** |
| Tiny / small-limit puzzles (BFS) | exact | 16 scored tiny puzzles, already optimal; the 32 puzzles with limit ≤ 10⁶ are not solvable by set BFS |
| Deep-search expert (beam 10 / budget 10k, **with ĥ**) relabelling every candidate | approximate. Beam 10 with hand `h` is −10% vs v2 but only ties `learned_v2`; beam 10 + ĥ is untested | about 10 s per state → a few hundred states/h/core **[not verified]** |
| LNS-improved programs (v12 + value_lns) as trajectories | approximate, the strongest available | free: 1,000 programs exist. Decisions are implicit and need reverse-engineering into (state, chosen decomposition) |

**The transfer risk is the key one.**
- Exact labels cover decisions whose best cost is 3–6 (eval distribution: 299 / 178 / 168 / 9 at cost 3 / 4 / 5 / 6).
- The expensive decisions are the 40–60-bit top-level ones, with costs of 10–20+, and no label exists for them.
- **DAgger-style relabelling** is the only principled bridge:
  1. Run the current policy.
  2. At each visited node, score every candidate with the slow expert: beam 10 with ĥ, or MITM where it reaches. The expert must be shown to beat the student first.
  3. Add the expert's ranking to the training set and retrain.
  4. Iterate 2–3 times.
- This is what `pair_oracle.md` §5 already proposes as "learning to rank with beam-10 winners".
- For whole-program decisions (target order, hub choice), the only expert is the LNS result. Label by "which value did the improved program build next from this state", which is noisy.

### 3.2 State and action representation
Everything is scale-free; no raw values appear.

- **State** (node n under register set S):
  - log2 n / log2 max S;
  - log2 |S|;
  - log2 max S / 64;
  - and for n, the `pair_oracle` features: near, div, rel.
- **Action** = an abstract decomposition, never a concrete value:
  - kind ∈ {add, sub, mul0, mulr, mulsub, dbl, inc};
  - radix size log2 a / log2 n;
  - number of residual children;
  - for each child, its class (in S, in P, other) and, for the "other" class, rel, near and div.
  - These are summed into 19 features (implemented in `evalrank.py: build`).
- **Difference vector** (DARP's Δ) = z(state, action)_query − z(state, action)_neighbour (the sign used in `evalrank.py`), in standardised feature space. It is meaningful because every coordinate is relative, so "my residual is 3 bits further from a register value than the neighbour's" carries over across puzzles.

### 3.3 Retrieval
- **Index.** A KD-tree (`scipy.cKDTree`) over standardised (state, action) vectors. Each entry stores its exact cost label.
- **Similarity.** Euclidean distance in z-space. Leave-one-puzzle-out holds during fitting: a neighbour from the same puzzle is excluded, otherwise retrieval leaks.
- **Transferable actions.** Retrieve per *candidate*, not per state. "Copy the neighbour's action" is undefined because values differ between puzzles. Instead, each query candidate is scored by the labels of its nearest neighbours in (state, action) space.
- **DARP-lite** prediction = mean_j [y_j + g(Δ_j)], where g is linear and is fitted on cross-puzzle train pairs. A neural g, with Deep Sets aggregation, is the full version.

### 3.4 Policy integration points, by expected value
1. **`FastPlanner.h` / candidate ranking in `pair_oracle.py`.** This is a drop-in replacement for ĥ. Headroom is unknown: beam 10 with hand `h` only ties `learned_v2`, and beam 10 + ĥ is untested.
2. **Backward demand search** (`bd_*`): rank the next u for `v = u·q ± r`. Same features, and it needs its own labels.
3. **Value-set LNS move proposal** (`value_lns.py`): bias *which value to cut* towards values whose recipe a retrieval model thinks is expensive. This is low-risk because acceptance is still checked exactly, but the kernel is numba at about 10⁴ moves/s, so a model call per move must be tiny.
4. **Column-generation pricing**: not recommended. `column_generation.md` shows the gain is capped by the master and the duals, not by pricing quality.

### 3.5 Evaluation protocol
- Fit on practice `P[2::4]`, select on `P[1::4]` and report once on `P[0::4]`, excluding tiny puzzles. Scored puzzles are used only for a final 25-puzzle transfer check (`puzzles.csv[7::40]`), as in `pair_oracle.md`.
- **Metrics:**
  - offline: top-1 accuracy, top-3 accuracy (the beam is 3) and mean regret in instructions against the exact label;
  - **online, the one that decides:** total program length of `learned_v2_vr128` with the new ranker on held-out practice, together with CPU seconds per puzzle.
- Select weights on program length, not on ranking accuracy (`pair_oracle.md` §4).

### 3.6 Expected gain against effort
Gains are quoted against the single policy `learned_v2_vr128` (182,171), before LNS. On the 177,150 portfolio after LNS they would be smaller, because they overlap with the portfolio and with LNS.

| Option | Effort | Expected gain on `learned_v2_vr128` |
|---|---|---|
| DARP-lite (kNN + linear Δ) replacing ĥ | 1 day | ≈ 0, at most −0.5%. Offline it does not beat ĥ or `h` on top-3 (§5); kNN at every Planner node also costs CPU |
| Full DARP (neural g, Deep Sets) + DAgger with a stronger expert | 4–6 days | −0.5 to −2% **[not verified]**. Most of it would come from DAgger and ranking loss, which a linear ranker also gets |
| **Improve the existing ranker:** more features + pairwise ranking loss on labels from beam 10 + ĥ, MITM or LNS + selection on program length | 1–2 days | −1 to −3% **[not verified; pair_oracle.md §5 estimate, single-policy, pre-LNS]** |
| For comparison: construction changes from `public_notebooks.md` (dictionary beam with wide leaves, virtual registers everywhere, faster LNS) | days | the 40k-of-55k gap lives here |

**DARP adds nothing specific here.**
- Its claimed advantage is better generalisation from *few* demonstrations. We have the opposite regime: cheap, unlimited labels, about 20k exact decisions/h/core.
- With abundant data, a parametric ranker fits the same local structure without retrieval cost.
- A simpler learned ranker captures most of what can be captured.

## 4. Optional further ideas (not pursued)
1. **Retrieval of sub-programs within a puzzle.** When building target t, retrieve the recipes of the most similar already-built targets in log-ratio space and try their shape. This is "case-based" reuse. The value-set LNS and hub sharing already exploit most of this.
2. **Per-instance on-the-fly ranker** (Khalil 2016): refit the 7 to 19 weights per puzzle during P5's first seconds, from beam-10 probes. It is cheap and directly analogous to learning to branch.

## 5. Feasibility experiment [measured]

**Setup**
- Single process, about 4 minutes of labelling and under 1 minute of evaluation, on a machine already at load 5.
- **States.** Mid-run register sets S taken from `learned_v2` programs at 35% and 70% of their length. Each was replayed to the register file.
- **Decisions.** Planner search nodes n for 2 random remaining targets, up to 6 nodes per target. Nodes that are in S or P, or solvable in 2 steps, are excluded, because they need no ranking.
- **Actions.** All first-step Planner candidates, about 40 per node.
- **Labels.**
  - Label = const + the sum of the **exact** BudgetTable(K = 3) costs of each candidate's residuals.
  - A residual of cost > 3 counts as 4, a lower bound. Such a label is marked inexact.
  - The label is exact within the Planner grammar and the sum-of-children cost model; it ignores sharing between children.
- **Strict hit metric** (`evalrank2.py`).
  - A pick counts as a hit only if its label is exact and equals the best exact label.
  - Regret is reported as a lower bound, because inexact labels are lower bounds.
  - Results are stratified by the best exact cost.
- **Split.**
  - Train/index: practice `P[2::4]`, 674 decisions, 25,533 candidates.
  - Eval: `P[0::4]`, 614 evaluable decisions, 27,098 candidates.
  - There is no puzzle overlap, and tiny puzzles are excluded.
- An earlier lenient metric (`evalrank.log`) counted ties with lower-bound labels as hits. It is superseded by the strict one.

**Results: top-1 / top-3 (the beam is 3), strict**

| Ranker | best = 3 (n = 299) | best = 4 (n = 178) | best ≥ 5 (n = 137): top-1 / top-3 / share of top-1 picks that are unlabelled |
|---|---|---|---|
| random | 12.4 / 31.4 | 12.4 / 29.2 | 6.6 / 18.2 / 67% |
| Planner `h` (v2) | 79.6 / **95.0** | 80.3 / **97.2** | 5.8 / 21.2 / 94% |
| learned ĥ (`DEFAULT_W`) | 81.6 / 94.0 | 84.8 / **97.2** | 8.0 / 21.9 / 90% |
| linear ranker, 19 new features | **83.6** / 94.3 | 82.0 / 96.1 | 7.3 / 20.4 / 92% |
| kNN retrieval, k = 5 | 81.9 / 93.0 | 80.9 / 94.9 | 9.5 / 24.8 / 89% |
| kNN retrieval, k = 20 | 79.3 / 93.0 | 86.5 / **97.2** | 6.6 / 25.5 / 92% |
| DARP-lite, k = 5 (kNN + linear Δ) | 81.3 / 92.6 | 82.6 / 95.5 | 8.8 / 27.0 / 90% |
| **DARP-lite, k = 20** | 81.6 / 93.0 | **89.3** / 96.1 | 8.8 / 24.8 / 89% |
| kNN k = 20 + linear blend | 81.6 / 94.0 | 86.0 / **97.2** | 7.3 / 21.9 / 93% |

Mean regret (a lower bound) in the best = 3 and best = 4 strata:
- 0.11–0.21 instructions per decision for every ranker;
- 1.8–1.9 for random.

**Reading**
- **Top-3 is what matters with beam 3, and nobody beats the hand-written `h`** (95.0% and 97.2%). The exact-best action is already in the beam almost always.
- **Top-1:**
  - Learned rankers gain 2–4 points at cost 3.
  - DARP-lite at k = 20 gains 9 points at cost 4 (89.3% vs 80.3%; vs ĥ +4.5).
  - The data cluster by puzzle (about 42 puzzles per slice), so the effective standard error is above the binomial 1.6–3 points. The cost-4 lead is suggestive, not established.
  - The difference correction does what the paper says it does: at k = 20 it improves on plain kNN at cost 4 (+2.8). But it ties kNN at cost 3 and loses top-3 to the global models.
- **At best cost ≥ 5, exact short-horizon labels run out.**
  - 89–94% of every ranker's top-1 picks have a residual of cost > 3, so their true cost is unknown.
  - This is the long-horizon transfer problem in miniature, and it is exactly where a policy would matter.
- These are offline ranking numbers only. Nothing here is extrapolated to a score.
