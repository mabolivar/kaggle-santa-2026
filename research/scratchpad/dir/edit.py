f='/home/user/kaggle-santa-2026/report/direction_review.md'; s=open(f).read()
def rep(a,b,cnt=1):
    global s
    assert s.count(a)==cnt,(a,s.count(a)); s=s.replace(a,b)
rep('''  1. *Per-target moves are closed.* Given the rest of the program, no target in 70 puzzles can be re-derived
     with ≤ 3 new values more cheaply than it is now (slack 0 after LNS; exhaustive search). At 4 new values, 0 of
     16 sampled targets have a derivation (§1, §4).''',
'''  1. *Per-target moves against the existing values are used up.* Given the rest of the program, no target in 70
     puzzles can be re-derived with ≤ 3 new values more cheaply than it is now (exhaustive search: slack 0 in
     split_beam + LNS and in v17, 1 instruction in v16). At 4 new values, 0 of 16 sampled targets have a derivation
     (§1, §4). By counting this is what a generic set of 300 values allows; it says the values are the problem,
     not the search over them.''')
rep('''- **Where the gap is.** In the joint choice of the non-private values, which are 56–78% of a program. For the
  independent family (36% of our total, statistically indistinguishable from random targets, §3) there is no
  structure to recover and, by symmetry, no "good basis" to select: what is left is search effort per instruction
  (multi-target rebuilds, more lineages). For the other families, 19% of targets are followers in a
  two-term-relation component, which is the one non-generic lead (§3, experiment 3).''',
'''- **Where the gap is.** On the facility-location side: in *which values exist*, not in how a target is finished
  from them. Against the public profile (scaled from `gap_analysis.md`), split_beam + LNS has all of its excess in
  single-target chain helpers (2,475 against about 1,390) and none in hubs; v16 is the mirror image (huge shared
  part, cheap targets). Neither builds helpers on purpose that make several later targets cheap (§1).
- **What limits a fix.** The independent family (36% of our total) is statistically indistinguishable from random
  targets (§3), so there is no structure to recover there, and counting says a helper that serves two random
  targets at shallow depth is rare. Whether deliberately chosen half-size helpers can still pay is a hypothesis to
  test (experiment 4), not something this review settles. For the other families, 19% of targets are followers in
  a two-term-relation component (§3, experiment 3).''')
rep('''(d) neither the oracle nor the per-target move set: the joint (multi-target)
  move set.''','''(d) neither the oracle nor the per-target move set: the choice of shared values, attacked
  with multi-target moves.''')
rep('''So a per-target move of the
   kind "rebuild t from the live value set with ≤ 3 new values" has nothing left to find.''','''So a per-target move of the
   kind "rebuild t from the live value set with ≤ 3 new values" has nothing left to find. For targets of 40 bits or
   more this is also what counting predicts (about 300⁴·4³ ≈ 2³⁹ three-step expressions over 300 values cannot
   hit a 2⁵⁰–2⁶⁰ range), so the result certifies that LNS is complete at this depth; it does not say targets
   cannot be cheaper with other values.''')
old4=s[s.index("4. **The private part cannot hold the 18% gap.**"):s.index("\n## 2. Counting floor")]
new4='''4. **The private part is large enough to hold the gap, but not with the current values.** Σ pc is 2,928 against a
   floor of 907 (one instruction per target); on the 10 worst puzzles it is 1,335 against 315, and the gap to
   public there is 521. The private cones of the big targets hold about 6 values (263 targets, 1,661 values). By
   counting, 6 new values is what a generic set of 300 values needs for a 59-bit target
   (7 leaves × 8.2 bits + op choices ≈ 63 bits). So the cones are as short as this W allows; shortening them needs
   a different W.
5. **Reach classes against the public profile.** Scaling the v16 counts of these 30 puzzles by the whole-set
   public / v16 ratios of `gap_analysis.md` §2.2 (0.80, 0.74, 0.68; a whole-set ratio applied to a hard subset, so
   indicative only) gives a public-like profile of about 1,390 / 1,190 / 2,180 helpers reaching 1 / 2–4 / ≥ 5
   targets. split_beam + LNS has 2,475 / 1,442 / 1,903. **Its whole excess (about +1,090) is in single-target
   chain helpers; its hubs are already at or below the public level.** v16 has the opposite profile.
6. **Accumulated values do not make later targets cheaper.** Raw split_beam pays 7.2 per target on average and
   7.6 in the second half of the target order; after LNS 6.5 and 5.6. `gap_analysis.md` §2.3 reports 1–4 per
   target for most of the second half in public on the worst puzzles. Our values are by-products of one target's
   residual chain; they are not chosen to serve the targets that follow.
7. **Decision.** The remaining gap is on the basis side: split_beam under-invests in helpers that serve several
   targets and over-pays per target (2.7 single-target helpers per target against about 1.5), while v16 over-builds
   a chain-shaped shared part. The per-target move set given the existing values is not the limit. The useful
   scalar for the total is **target bits per instruction**: 5.1 (v16) → 6.1 (split_beam) → 7.4 (public) on the
   hardest puzzles. §2 gives the counting ceiling for that number.
'''
s=s.replace(old4,new4)
rep("(4.7–5.8 against 4.5–5.3), above 40 bits they are\n  (4.6 against 6.0–7.1)","(4.7–5.8 against 4.5–5.3), above 40 bits they are\n  (4.6–4.7 against 6.0–7.1)")
rep("d = 4 (two of three shapes, `probe4.py`): 0 hits in 16 targets","d = 4 (two of three shapes, without squarings of new values, `probe4.py`): 0 hits in 16 targets")
i=s.index("| 1 | **Multi-target ruin and recreate"); j=s.index("| 5 | **Root moves**")
rows='''| 1 | **More split_beam lineages, per-puzzle minimum.** Vary seed, target order (cheapest first / largest first / random), K ∈ {96, 128, 160}, β ∈ {6, 7, 8}; LNS only on the best two per puzzle. | 1.5–3% | No new code; 8 raw lineages ≈ 20 CPU-h for the 634 puzzles | On the 30 puzzles the minimum over 8 raw lineages is < 2% below one lineage → stop. | Minimum of 2 lineages −0.7%, of 3 −1.1% (`split_beam.md`). The curve has to keep falling to pay. It also measures the per-puzzle variance, which bounds what 2 and 4 can find. |
| 2 | **Multi-target ruin and recreate with split_beam as the repair.** Destroy the private cones of 3–6 targets (15–40 values, chosen by shared operands), re-plan them jointly with `plan_target` against the remaining values (pool = the 128–192 most relevant), squeeze, accept on ≤. Run after the ≤ 3-value moves stall. | 1–4% | 1–2 days of code; 2–4 CPU-min per puzzle | First hour: re-plan each target alone against the rest of its final program; if Σ max(0, pc − plan) < 1% the single-target form is dead. Then: on the 30 puzzles, 120 s gives < 1.5% beyond 120 s of the current LNS → stop. | The gain cannot come from pool size (saturated). It has to come from early targets being re-planned with values built later, and from several targets changing helpers together, which no current move does. Two lineages 10% apart exist for the same puzzles, so better programs exist outside the single-target neighbourhood. |
| 3 | **Relation-first construction for structured puzzles.** Build the rel2 components, compute exact arc costs c(t \\| u) with ≤ 3 new values, take the minimum-cost arborescence per component, build leaders with split_beam and followers along the arcs, then LNS. Per-puzzle minimum with the current program. | 1–3% (ceiling: 3,860 followers × 1–2 instructions ≈ 2.5–5%) | 1 day of code; seconds per puzzle | On 20 practice `shared` puzzles (38% followers) the result after 30 s LNS is < 3% below the same pipeline without it → stop; do not run on the scored set. | 19% of non-independent targets are followers with a relation worth 23 bits; flagged targets below 40 bits are currently no cheaper than unflagged ones. Weak point: the slack-0 result says the relations are already used locally. |
| 4 | **Deliberate shared helpers in split_beam** (the step `split_beam.md` lists as not implemented). When a target needs a bootstrap split, score each candidate H ≈ r / X by the residual bits it clears summed over *all* remaining targets (against H·M), not for this target alone; add one sharing term to the rank (new value reused by another remaining target's best plan). | 0–3% | 1 day | On the 30 puzzles: single-target helpers per target do not fall below 2.4 (now 2.7), or the raw total is not ≥ 2% below 6,901 → stop. | For: readings 5–7 of §1; this is the only experiment that attacks the measured excess directly. Against: for random targets a half-size H lands within 2^(b/2) of a second target with probability about 2⁻¹⁵ per candidate, so the summed gain per helper may be a few bits. This experiment decides whether "no basis is better than another for random targets" is true. |
'''
s=s[:i]+rows+s[j:]
i=s.index("**Order.**"); j=s.index("### Verdicts on the user's ideas")
s=s[:i]+'''**Order.** 1 first (no code), then 4 and 2 on the 30 puzzles, 3 on practice only.

**Not ranked: register-aware pool at K = 160–192** (evict by last planned use so the squeeze stays exact). Its
ceiling is measured: 6,865 → 6,728 planned values (−2.0%) on ≥ 30-bit puzzles, which hold 82% of the total, so at
most 1.6%. Do it only if 4 shows that more live helpers pay.

**Sum.** Optimistically 1–4 give 5–10% with overlap, i.e. 137–145k. The shortfall to 121.6k is at least 15k. The
public route from a 146.5k single constructor run to 124.5k took about four weeks of pooled work (per-puzzle
merging of 200+ sources, hundreds of core-hours and a GPU, per `public_notebooks.md` §0). We are at the
constructor level of that history. I would put the chance of ≥ 20% from our own lineages before the deadline
below 5%, and plan for 8% ± 3. Experiment 4 is the only one that could change this estimate, because it is the
only one aimed at the structural excess rather than at search effort.

'''+s[j:]
rep("That is experiment 3\n  for structured puzzles; for independent targets counting says such a q does not exist at shallow depth.","That is experiment 3\n  for structured puzzles and experiment 4 for the rest; for independent targets counting says such a q is rare\n  at shallow depth.")
rep('''- Basis selection in the facility-location sense only exists for the structured families (experiment 3). For the
  independent family any basis is as good as any other in expectation, so the only lever is joint re-planning of
  several targets against a larger value set (experiment 1) and more independent attempts (experiment 2).''',
'''- It is the basis: which shared values exist (§1, readings 5–7). For the structured families the candidates are
  recoverable from the relation components (experiment 3). For the independent family the hypothesis to test is
  whether helpers chosen for several targets at once beat by-products (experiment 4); if not, what remains is
  joint re-planning (experiment 2) and more independent attempts (experiment 1).''')
rep('''- "By symmetry no basis is better" for independent targets is an argument, not a measurement. Experiment 2 tests
  it: if a few lineages differ by much more than 1–2% per puzzle, some pools are better than others and the
  argument is wrong.''','''- "No basis is better than another for random targets" is a hypothesis from counting, not a measurement.
  Experiments 1 and 4 test it: if lineages differ by much more than 1–2% per puzzle, or deliberately shared
  helpers cut the single-target chains, it is wrong and the estimate in §5 is too low.
- The public-like reach profile in §1 uses whole-set ratios on a hard subset.''')
open(f,'w').write(s)
print('ok')
