# DAgger and imitation-learning-for-search: research notes for a Pulse-expert redesign

Status: research note, not committed. Written 2026-12-18; revised the same day after reading the primary PDFs.

**Sources and tags.** I read these PDFs in full text (pdftotext): DAgger (arXiv 1011.0686v3, 16 Mar 2011),
Ross & Bagnell 2010 (PMLR v9), AggreVaTe (arXiv 1406.5979), LOLS (arXiv 1502.02206), Gasse et al.
(arXiv 1906.01629 including the supplementary), SaIL (arXiv 1707.03034) and retrospective imitation
(arXiv 1804.00846). He, Daumé & Eisner 2014 is not on arXiv and its host (proceedings.neurips.cc) is
blocked here, so it remains secondary. Khalil et al. 2016 was not fetched; I use Gasse et al.'s
description of it. Tags:

- **[P]** read in the primary PDF (with section, algorithm, theorem or figure reference);
- **[S]** secondary source (search summaries, slides);
- **[R]** my recall, not verified.

---

## (a) DAgger as published (Ross, Gordon & Bagnell, AISTATS 2011 / arXiv 1011.0686v3)

**Algorithm 3.1 "DAgger", verbatim** [P, §3]:

```
Initialize D ← ∅.
Initialize π̂_1 to any policy in Π.
for i = 1 to N do
    Let π_i = β_i π* + (1 − β_i) π̂_i.
    Sample T-step trajectories using π_i.
    Get dataset D_i = {(s, π*(s))} of visited states by π_i and actions given by expert.
    Aggregate datasets: D ← D ∪ D_i.
    Train classifier π̂_{i+1} on D.
end for
Return best π̂_i on validation.
```

- **Which states get labelled.** *Every* state visited by the mixed policy π_i is labelled with the expert's
  action [P, Alg. 3.1]. There is no gating and no mistake window. The paper's rationale is that "we are
  building up the set of inputs that the learned policy is likely to encounter during its execution" [P, §3].
  It interprets the algorithm as Follow-The-Leader: train on all data so far [P, §3]. The finite-sample
  analysis takes **m trajectories per iteration** [P, Thm 3.3, Thm 4.2].
- **β schedule** [P, §3]:
  - "We will typically use β_1 = 1", so no initial policy is needed.
  - β_i = p^{i−1} gives an expert probability that decays exponentially.
  - "The only requirement is that {β_i} be a sequence such that β̄_N = (1/N) Σ β_i → 0."
  - The parameter-free β_i = I(i = 1) "often performs best in practice".
  - Rationale for mixing: "the first few policies, with relatively few datapoints, may make many more
    mistakes and visit states that are irrelevant as the policy improves."
- **Returned policy.** "Best π̂_i on validation" [P, Alg. 3.1]. Footnote 3 adds that the same guarantee holds
  for a policy that picks one π̂_i uniformly at random [P].
- **Guarantees** [P, §2–4]. The assumptions are a strongly convex, bounded surrogate loss ℓ that upper-bounds
  the 0-1 loss to π*, and β_i ≤ (1 − α)^{i−1} for a constant α independent of T.
  - **Thm 2.2** defines u: if Q^{π*}_{T−t+1}(s, a) − Q^{π*}_{T−t+1}(s, π*) ≤ u for every action a, i.e. one
    deviation followed by the expert costs at most u extra, then J(π) ≤ J(π*) + uTε.
  - **Thm 3.1**: if N is Õ(T), some π̂ ∈ π̂_{1:N} has E_{s∼d_π̂}[ℓ] ≤ ε_N + O(1/T). Here
    ε_N = min_{π∈Π} (1/N) Σ_i E_{s∼d_{π_i}}[ℓ(s, π)], the best loss in hindsight on the *learner-induced*
    distributions.
  - **Thm 3.2**: if N is Õ(uT), then J(π̂) ≤ J(π*) + uTε_N + O(1).
  - **Thm 3.3 and 3.4** (finite sample): with m = O(1) and N = O(T² log(1/δ)), or N = O(u²T² log(1/δ)), the
    same holds with the training loss ε̂_N.
  - **Thm 4.1** gives the general form ε_N + γ_N + (2ℓ_max/N)[n_β + T Σ_{i>n_β} β_i], where n_β is the
    largest n with β_n > 1/T (from Lemma 4.1: ‖d_{π_i} − d_{π̂_i}‖₁ ≤ 2Tβ_i).
  - Contrast with **behaviour cloning**: J ≤ J* + T²ε, which is tight (Ross & Bagnell 2010, Thm 2.1) [P].

## (b) The experiments [P, §5]

| | Super Tux Kart (§5.1) | Super Mario Bros (§5.2) |
|---|---|---|
| Expert | **Human**: "demonstrations of the correct steering (analog joystick value in [−1, 1]) for each of the observed game images". Fixed speed, Star Track course | **"Near-optimal planning algorithm that has full access to the game's internal state and can simulate exactly the consequence of future actions"** |
| How learner-visited states were labelled | **Not described in the paper.** The text says only that the human provides steering for each observed image | Not described beyond Alg. 3.1. The planner can be queried in any simulator state |
| Features | LAB colour of each pixel of a 25×19 resize of the 800×600 frame (fn. 4) | 22×22 cell grid around Mario × 14 binary features per cell, history of the last 4 images, last 6 actions and Mario's state: **27,152 sparse binary features** (fn. 5) |
| Learner | Linear controller, ridge regression λ = 10⁻³, steering updated at 5 Hz | 4 independent linear SVMs (left, right, jump, speed), λ = 10⁻⁴, SGD, 5 Hz |
| Data per iteration | "1 lap of training per iteration (~1000 data points)" | "5000 data points per iteration (each stage is about 150 data points if run to completion)" |
| Iterations | 20 | 20 |
| β | I(i = 1). SMILe baseline α = 0.1 | Tried I(i = 1) (D0) and p^{i−1} for p ∈ {0.1, …, 0.9}. **Best p = 0.5 (D0.5)**; p = 0.9 shown as the slow case. SEARN α best 0.4, SMILe α = 0.1 |
| Metric | Average falls per lap (95% CI), Fig. 2, after 1, 5, 10, 15 and 20 iterations | Average distance per stage before death or timeout (stage length about 4,200–4,300; random difficulty-1 stages, 60 s limit), Fig. 4 |
| Result | Supervised learning does not improve with more expert laps. SMILe about 2 falls/lap after 20 iterations. **DAgger "never falls off the track after 15 iterations"** and "almost never" after 5 | Supervised stagnates: Mario gets stuck against obstacles the expert always jumps early. **D0.5: 3,030 vs. D0: 2,980**. With the indicator, many early samples are of Mario stuck in the same place; a little expert control "unsticks" him and diversifies data. 0.9^{i−1} still improving at 20 iterations |

Handwriting (§5.3): 20 iterations, DAgger 85.5% character accuracy, vs. 83.6% supervised and 82% without structure [P].

The 2010 paper (same tasks, for SMILe) records Kart demonstrations at 15 Hz, ~1,000 points per lap, 3 laps
per iteration [P, §5]. It also states that cost-to-go training "requires the ability to try several actions
from the same state ... [which] can only be achieved if we have the ability to restart the system in any
particular state, which is usually not the case in practice" [P, §3]. **We do have that ability**: Pulse can
run from any state.

**Mapping to us.** Mario is the analogue: an automated planner with exact simulator access, labels at
learner-visited frames, a fixed number of labels per iteration (5,000), 20 iterations, and a small
nonzero β helping slightly.

## (c) Predecessors and follow-ups

| Paper | States labelled | Expert / label | Loss | Cost handling | Relevance to us |
|---|---|---|---|---|---|
| Ross & Bagnell 2010, **Forward training** (Alg. 3.1) [P] | At iteration i, step-i states from rolling out the already-trained π_1..π_{i−1} | Expert action at step i | 0-1 classification, one policy per time step | T iterations; J ≤ J* + Tε̄ times a u-type factor [P, §3] | Non-stationary and needs a fixed T, so impractical for us |
| Ross & Bagnell 2010, **SMILe** (Alg. 4.1) [P] | States of the stochastic mixture π^n = (1−α)^n π* + α Σ (1−α)^{j−1} π̂*_j | Expert action | Classification | α = O(1/T²), N = O(T² log T) for near-linear regret [P, quoted in DAgger §2] | Superseded by DAgger |
| SEARN (Daumé, Langford & Marcu 2009) | States of the current policy; costs per action from rollouts of the current policy [P, as described in AggreVaTe §2.5] | Cost-to-go estimates | Cost-sensitive classification; stochastic policy interpolation | Rollouts per action per state | AggreVaTe §2.5 calls SEARN a special case of AggreVaTe |
| **AggreVaTe** (Ross & Bagnell 2014, Alg. 1) [P] | **For each of m data points per iteration: a new trajectory; sample t uniformly in {1..T}; run π_i (β-mix) up to t−1; execute an exploration action a_t; run the expert from t+1 to T and observe Q̂** | Expert cost-to-go Q*(s, a); "may be estimated by rollout, or provided by the expert" (fn. 3) | Cost-sensitive classification, or argmin of a regressed Q (§2.3). The full-information variant gets a cost vector for all actions | m data points per iteration, one per trajectory. Thm 2.1: J ≤ J* + T[ε_class + ε_regret] + O(Q_max T log T/(αN)) | **Directly applicable.** Pulse gives Q*(s, a) for any a. §2.5 limitation: if the expert is far better than any policy in Π, its cost-to-go is optimistic (the "narrow road by the cliff" example) |
| **LOLS** (Chang et al. ICML 2015, Alg. 1, Table 1) [P] | Roll in with the **learned** π̂_i for t steps. **For every t in [0, T)**, try **every** action a; roll out with π_ref (probability β) or π̂_i | c(a) = ℓ(e(a)) − min_{a'} ℓ(e(a')) (Eq. 2) | Online cost-sensitive multiclass; returns the averaged policy | T × \|A\| rollouts per example | Table 1: roll-in with the reference is "inconsistent"; learner roll-in with reference roll-out is "not locally optimal" *only when the reference is suboptimal* (§3); learner roll-in with mixture roll-out is "good". With Pulse optimal (small residuals), learner roll-in plus Pulse roll-out is sound |
| DART (Laskey et al. CoRL 2017) [S] | Expert's own states with injected noise tuned to the learner's error | Supervisor action | Supervised | Avoids on-policy queries | Only needed when the expert cannot label arbitrary states. Pulse can |
| He, Daumé & Eisner NeurIPS 2014 [S] | Nodes visited by learned node-selection and pruning policies (DAgger) | Oracle that knows the optimal solution (expand optimal nodes, prune the rest) | Ranking + pruning classifiers | Oracle is cheap because training instances are pre-solved | A pre-solved instance makes the expert nearly free |
| Khalil et al. AAAI 2016 [P via Gasse supp. §2] | **Online, per instance**: strong-branching (SB) decisions observed on the initial nodes, then the learned ranker takes over; candidates limited to the top 10 by pseudocost | SB ranks | SVMrank | Expert only at the start of each solve | Not DAgger: labels come from expert-driven states |
| **Gasse et al.** NeurIPS 2019 [P, §4.1 and supp. §1] | **Behaviour cloning, not DAgger.** Solve training instances with SCIP (new random seed each solve) and record node states plus SB decisions, until **100,000 training / 20,000 validation samples**; 6,198–11,322 solves (supp. Table 1) | Re-implemented `vanillafullstrong` SB, to avoid side effects on the solver | Cross-entropy (Eq. 3) | Large instances "computationally prohibitive" (§6) | The states come from the solver's own trajectory. My earlier claim of a 5% SB / pseudocost mixture is **not in the paper text**. It may be in their code [R, unverified] |
| **SaIL** (Bhardwaj et al. CoRL 2017, Alg. 2) [P] | Roll out the search with π_mix = β_i π_OR + (1 − β_i) π̂_i. At **k = 50 uniformly sampled timesteps** per search, take a random action and label it | **Clairvoyant oracle** solved once per world by dynamic programming: optimal cost-to-go for *all* vertices, so many labels per oracle call | Squared loss on cost-to-go (Eq. 5–6) | N = 15 iterations, β_0 = 0.7, m searches per iteration. **Converges by about iteration 6–8** (§4). Returns best on validation | **Closest analogue:** an exact solver queried at learner-visited search states, uniform-t sampling, one solve giving many labels |
| **Retrospective imitation** (Song et al. 2019, Alg. 1–3) [P] | The learner's own search traces | Retrospective oracle: shortest path to a found terminal *within the learner's trace* (Alg. 2) | DAgger or SMILe on those labels; error = #non-optimal actions / length of the retrospective trace | No external expert after the initial demos | Alg. 3 **scales the instance size up step by step**: mazes 11×11 to 31×31, 48 training mazes per size, ~100k data points (§6) |

Coverage note: beyond He 2014, SaIL and retrospective imitation, I found no other confirmed work using an
exact solver as expert from learner-visited states. The search was brief, and routing-specific work is not covered.

Common pattern in the primary sources [P]: roll in with the learner; aggregate all data and retrain
(FTL); a fixed number of samples per iteration (DAgger 1k/5k, AggreVaTe m, SaIL m·k); 15–20 iterations;
return the best iterate on validation.

## (d) Lane D compared with published DAgger

Source: `origin/frontier/d-dagger:docs/plans/frontier/D_{manifest,report,report_addendum}.json`.

| # | DAgger as published | What D did (evidence) | Likely effect |
|---|---|---|---|
| 1 | Label **every** state visited by π_i [Alg. 3.1] | Fresh queries only when ≤ 8 targets remain, and only for the first mistake plus the next 3 decisions; otherwise abstain. Abstentions: 189 in `frozen_final_summary.counts` (Σ `status_abstain` = 179; the two counters differ, both reported). `out_of_scope_priority_window` = 104/27/0. Of 378 visited states, 107 learner-visited states received labels | The aggregate is not d_π̂, so the ε_N in the bound is measured on the wrong distribution. Early, high-target states, where trajectories go wrong, are never corrected |
| 2 | Expert action should be expressible by the learner | `coverage` (= `expert_coverage_unassisted`): arithmetic in menu 148/148, **exact write (arith × destination) in menu 5/148**. Round 1 `expert_menu_miss` = 89. Off-menu writes were "retained and logged", and the canonical lowest-empty destination "weakly dominates every overwrite" (manifest), so an equally good in-menu write may often have existed | *Consistent with* a realizability problem: the expert's exact move usually could not be imitated, and the labels relied on the dominance argument. Not proven to be the main defect. The value-set relaxation removes the question entirely |
| 3 | Constant data per iteration (1k/5k); 20 iterations [§5] | Episodes per round 44 → 8 → 1. Round 3: 13 queries, **13 timeouts**, 0 fresh labels. Round 2: 26/38 timeouts | Effectively one DAgger iteration |
| 4 | One expert label (action) per visited state | 1,318 queries, 143 exact, 133 timeouts, 7,057 CPU s. Per-round "queried" sums to only 104. The other ~1,214 are **unexplained in these files**; probably the 12-alternative certification queries per state (`alts_per_state` = 12, 5 s cap), but not confirmed | Most expert CPU went to certifying negatives rather than labelling more visited states |
| 5 | Expert answer used as the label | Label only if U == L certified; otherwise abstain | Biases labels toward easy, near-terminal states |
| 6 | "We will typically use β_1 = 1" [§3]: iteration 1 = expert trajectories on the training tasks | Initial fit on 148 writes from 44 certificates, 34 of them late-suffix (R) cohorts, i.e. effectively β = 1, 0.5, 0.25, 0; the coin is flipped only when the expert action is certified | Tiny, end-heavy initial distribution. Conditioning the coin on certification adds a further selection bias |
| 7 | No forced errors | Forced mistakes when an episode had no natural error (19) | A LOLS-like deviation probe. Harmless as a diagnostic, and correctly excluded from the gates |
| 8 | Retrain on all data (FTL); return best on validation | Fresh init each fit on the aggregate, which is consistent with FTL. Final fit returned | Fine. Minor: no validation-based selection |
| 9 | Compare against behaviour cloning with matched data | Static baseline `matched: false` (deadline hit, 0 extra s), yet the gate field reads `beats_matched_static: true`. Completed without fallback: DAgger 9/66, static 8/66, builder 66/66; totals (5,235 vs 5,258 vs 5,229) are dominated by fallback. On the 8 items both completed (`co_completed_dagger_static`): DAgger 31 writes, static 54, builder 25 | Weak positive signal for DAgger over static (n = 8, and static had 148 labelled states vs. 255, so it is not label-matched); both remain worse than the builder. Note that `frozen_final_summary.gates` (savings 23, 9 parents) and the top-level `gates` (savings 9, 5 parents) disagree |

The loss (multi-positive with merged ties, unknown alternatives not used as negatives) agrees with
the cost-sensitive view in AggreVaTe and LOLS. That part was sound.

## (e) Recommended loop for the relaxed value-set graph

What the papers prescribe is marked **[paper]**. The rest is **[ours]**, my recommendation.

1. **Why the relaxation helps [ours, a short proof; u as defined in DAgger Thm 2.2].** State s = set of values; a move adds v. Adding a
   value never hurts: V*(s ∪ {v}) ≤ V*(s), because any plan from s still works. Making v first is
   one possible plan from s, so V*(s) ≤ 1 + V*(s ∪ {v}). Hence for every legal move,
   **Q*(s, a) − V*(s) ∈ {0, 1}**: a mistake costs exactly one write and never compounds. In DAgger's
   terms u = 1, and the excess length of a rollout equals its number of non-optimal moves. This
   gives a clean per-step metric. It also means **the expert's old remaining plan stays valid after a
   learner mistake**, so it is always a fallback upper bound and a warm-start incumbent for Pulse from
   the mistake state.
2. **Action space [paper: DAgger's guarantee needs some π ∈ Π with small loss on the aggregate (§4.2); AggreVaTe §2.5 shows the failure when Π cannot follow the expert; ours: how].** The learner scores every legal new value (or a
   candidate generator whose *recall of Pulse's optimal move* is measured and kept ≈ 100%). Log
   "expert move in menu" every iteration and stop if it drops.
3. **Iteration 0 [paper: β_1 = 1].** Run Pulse to optimality on the training instances and label every
   state on the optimal paths. Labels should be the **set** of optimal moves A*(s) where affordable:
   a ∈ A*(s) iff Pulse from s + a proves V* ≤ V*(s) − 1, a feasibility check with a tight bound.
   Otherwise use the single Pulse move as positive and leave the rest unknown, as D did. Because
   Q* − V* ∈ {0, 1}, A*(s) *is* the full cost vector of AggreVaTe §2.3 / LOLS Eq. 2 [paper + ours]. As in
   SaIL (one oracle solve gives many labels) [paper], every state on a proven-optimal Pulse path is
   labelled exactly at no extra cost.
4. **Iterations i ≥ 1 [paper: β_i = I(i = 1) or p^{i−1}; Mario's best was 0.5^{i−1}; roll in with the learner].** I recommend [ours] β_i = 0.5^{i−1} if early rollouts waste labels on hopeless states (Mario's "stuck" effect), else I(i = 1). Roll out π̂_i greedily on every
   training instance. Do not stop at the first mistake: continue to the end (cap ≈ 2·V* + slack).
5. **Which states to label [paper: all visited states (DAgger); one uniform t per trajectory (AggreVaTe Alg. 1); k = 50 uniform t per search (SaIL Alg. 2)].** If Pulse
   is cheap enough, label all visited states. Otherwise sample k states per trajectory **uniformly over
   time steps**, not just after the first mistake and not only near the end. Stratify reporting by
   remaining-target count. Cache labels by canonical state (frozenset of values plus remaining targets).
6. **Expensive or timed-out labels [ours].** Use anytime Pulse with the cap seeded by the incumbent
   from item 1. If U == L, the label is exact. If not, use the incumbent's first move as a
   down-weighted positive and record the gap. Never silently abstain; report the timeout rate per
   stratum. To keep labels exact, follow **retrospective imitation [paper]**: start with instances
   small enough that Pulse is exact from any state, then grow instance size across iterations.
7. **Training [paper: FTL on the aggregate].** Retrain on all data each iteration, using a cross-entropy
   over A*(s) (sum of probabilities on positives). Hold out instances and return the best iterate on
   validation.
8. **Iterations and budget [paper: 20 iterations with constant data per iteration (DAgger §5); 15 iterations, converged by 6–8 (SaIL §4); ours: numbers].**
   Fix the per-iteration label budget (e.g. equal to the iteration-0 label count, in states, not CPU).
   Plan 8–20 iterations. Kart needed about 15.
9. **Measure each iteration [ours].**
   - On held-out instances: mean excess = learner length − V* (or − LB), and completion rate.
   - ε̂_i = fraction of learner-visited states where the learner's move ∉ A*(s), measured on new labels
     *before* training on them. This is the quantity DAgger's bound uses.
   - Label coverage, timeout rate, CPU per label, expert-in-menu rate.
   - A behaviour-cloning baseline trained on the same number of labels.
10. **Stop rules [ours].** Stop when ε̂ and the held-out excess have not improved for 3 iterations, or
    the budget is spent. Stop immediately if the expert-in-menu rate falls below about 99% or the
    timeout rate exceeds about 20% in any stratum; either one invalidates the labels.

Caveat [ours]: a relaxed policy still has to be scheduled onto 48 physical registers for submission.
That scheduling step is outside this loop and should be measured separately.

## (f) Learning inside the search: He, Daumé & Eisner 2014, and Khalil et al. 2016

Both PDFs were supplied by the owner on 2026-12-18 and read in full. Tags: [P] is paper text, [ours] is our reading.

### He, Daumé & Eisner, "Learning to Search in Branch-and-Bound Algorithms" (NIPS 2014)

- **Two learned policies inside B&B** [P, §3]:
  - node *selection* is a linear ranking of the open nodes in the queue;
  - node *pruning* is a binary choice (prune or expand) for each popped node.
  - Branching and bounding stay as in the solver.
- **Oracle** [P, §3]: it knows the optimal solution of each training instance, which comes from solving it with SCIP first.
  - It always expands the "optimal node", the one whose subtree contains the optimum, and prunes every other node.
  - The authors explicitly give up proving optimality, to find a good solution fast.
- **DAgger** [P, Alg. 1–2]:
  - Iteration 1 runs the oracle policies. Later iterations run the learned policies.
  - At every push, the label says the optimal node should rank above every other node in the queue. At every pop, the label is "prune" unless the node is optimal.
  - Data are aggregated and the best iterate on the dev set is returned.
  - The training set is split into subsets, one per iteration, for two passes in total. More passes overfit.
- **Weighting** [P, §5]:
  - Examples near the root weigh more: weights decay at rate 2.68/D, giving 5 at depth 1 and 1 at 0.6D.
  - The "prune" class is up-weighted (1–8×) for high precision, because each pruned optimal node loses the optimum.
- **Results** [P, Tables 1–2]:
  - 1.2–4.7× faster than SCIP, with an optimality gap under 1% on 3 of 4 libraries (under 10% on CORLAT).
  - Most of the gain comes from *pruning*; the pruning-only variant is about as good.
  - Node-selection comparison error was 0.32–0.80, so features could rarely tell the optimal node apart.
  - Theorem 1 bounds the expected branches in terms of the ranking error ε and the pruning errors ε₁, ε₂. The mean depth of the first wrong prune is 1/ε₂.

### Khalil, Le Bodic, Song, Nemhauser & Dilkina, "Learning to Branch in Mixed Integer Programming" (AAAI 2016)

- **Imitates an expensive expert (strong branching, SB) with a cheap learned ranking, on the fly, within one instance** [P]. This is supervised learning only; there is no DAgger correction.
- **Three phases** [P, "Overview"]:
  1. SB decides the first θ = 500 nodes and labels the candidates.
  2. An SVM-rank model is trained.
  3. The learned ranking decides the rest of the search.
- **Labels** [P, Eq. 3]: a candidate is labelled 1 if its SB score is at least (1 − α) × the best score, with α = 0.2. This bipartite ranking takes a relaxed "top", because several candidates can be equally good.
  - Loss: pairwise ranking, each node weighted by 1/|P_i| [P, Eq. 4–5].
  - Features: 72 atomic features plus pairwise products, normalised per node.
- **Results** [P, Tables 2–3]: 36% fewer nodes than pseudocost branching and 16% fewer than SB+PC, at comparable time, and within 3% of CPLEX's default in nodes. The learned models differ a lot between instances (Spearman 0.16).

### What this means for us [ours]

1. **Learned *ordering* inside Pulse is safe; learned *pruning* is not.**
   - Changing the order in which Pulse tries moves or pops states never affects exactness, because every prune still rests on the admissible bound. So proofs survive.
   - A learned prune, as in He et al., gives up the proof. It could only be an optional anytime mode, never the proving mode.
2. **He et al.'s "optimal node" maps exactly onto our states.**
   - A state S reached with g writes is on an optimal path iff g + V*(S) = OPT.
   - Because Q* − V* ∈ {0, 1} (section e.1), this is a single Pulse check from S with bound OPT − g.
   - So the oracle of He et al. is available to us exactly, with no proof-free shortcut.
3. **Khalil's on-the-fly scheme is a cheap first experiment needing no training corpus:**
   - inside one instance, Pulse ranks the children of its first θ expansions with the expensive signal, the decide-backed LB (KTD5);
   - fit a ranking on cheap move features;
   - then order the remaining moves by the learned score and keep the full bounds.
   - The measure is expansions or CPU to the same U or proof, compared with the current ψ ordering.
4. **Three uses of the same Pulse expert, by risk:**
   - (a) learned move ordering inside Pulse: exact and safe;
   - (b) a DAgger policy that builds programs on its own: section e, heuristic;
   - (c) learned pruning for an anytime mode: heuristic, no proof.
   - (a) is the lowest-risk next step and does not depend on U6.
