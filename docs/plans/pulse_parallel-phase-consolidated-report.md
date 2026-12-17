**Parallel Pulse research phase: consolidated comparative report** (plan `a55465e`, handoff issuecomment-7806460520)

**Scope.**
- **Units:** U1–U5 ran in parallel in isolated worktrees. U6 merged them as integration (b969514). U7, the split_beam alternatives follow-up, was added on request. M12 ran independently.
- **Base:** frozen at `a55465e`, solver `93a4bc5`. Manifest pinned: puzzles, v18 and dev30 hashes, seed, and the 37 dev30 IDs.
- **Timing:** all timed runs were serialized on one core under a shared lock.
- **Defaults:** everything is opt-in. No solver default changed, no full-dataset run, no Kaggle submission. v19 (151,994) stays on hold; v18 (152,146) is still the best submitted.

**How to read the decisions.** Each decision names what it was compared against:
- **own control:** the matched arm on the same IDs and budget;
- **practical limit:** memory, coverage or CPU;
- **v18:** information only, never the reason for a decision.

Every unit's full report is linked and posted verbatim on this PR.

## Summary table

| Unit | Question | Denominator | Main result | Uncertainty / cost | Basis | Decision | Report |
|---|---|---|---|---|---|---|---|
| U1 families | Do helper families make reusable joint plans? | Tiny fixtures; 222 real pairs | Tiny counts reproduce exactly (915/1,007/1,008). From real starts, 216/222 pairs have no plan; on cuts the union equals the cone. | Tiny counts exact; real coverage measured on 222 pairs only | Practical limit: generation coverage | Defer, blocked on real-scale generation | [U1](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808481992) |
| U2 union | Exact vs greedy selection of helper unions | 900 own instances; 5,041 U1 pairs | Exact branch and bound is never worse than greedy. Better on 95/900 and 305/5,041. | Proxy objective only; selection CPU negligible | Own control (greedy) | Keep opt-in; proxy only | [U2](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808482380) |
| U3 slack | Slack projections and zero-slack closure | 330,665 cuts | 0 discrepancies. Projections don't pay; closure is subsumed by join3/join4. join4: 21,980 decisions/s (tiny). | Throughput on tiny instances only | Own control (join3/join4) | Defer | [U3](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808482772) |
| U4 overlap | Shared-helper overlap repair of existing programs | dev30, 37 IDs; 25k cuts | 0 feasible repairs: 23,595 cuts proved infeasible, 1,174 unknown. The pipeline works on the sample submission (−10,555). | 1,174 cuts unresolved | Exact proof plus practical limit; 0/37/0 vs v18 is info only | Defer for score; keep as proof tool | [U4](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808483215) |
| U5 join audit | Why bidirectional meets don't pay | dev30; 1,272 replayed bridge wins | 96% of meets are intrinsically too costly. The live ranking change ties its replicate (7,525 vs 7,525). Only scored_0835 shows a better pair. | 2 s wall per arm; replicate tie shows noise ≥ ranking effect | Own control (start-only arm and replicate) | Defer live tuning | [U5](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808483634) |
| U6 integration | Do U1+U2+U4 compose into gains? | Real cuts | 0 cuts have alternatives for all 4 obligations. hmax 3–4 needs more than 25 GB. Exact beats greedy on 263 family–cut pairs. 0 discrepancies on negative controls. | Memory-bound (> 25 GB at hmax 3–4) | Practical limit | Stop this integration path | [U6](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7809580829) |
| U7 split_beam alternatives | Joint window selection over K plan alternatives | dev30, 37 IDs | Raw total flat (6,376 vs 6,367). With pool-96 retry on both sides: 6,287 vs 6,337 (18/15/4) at 1.21× CPU. After 10 s LNS: 6,038 vs 6,057 (16/8/13). | Single seed, 37 IDs, post hoc retry rule, wall-limited LNS; about 1.2× CPU | Own matched control plus CPU-extra control | Continue opt-in (alt-exact K=8, window 3); drop greedy | [U7](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7811580054) |
| M12 shared helpers | Shared-helper constructor in the portfolio | dev80 | 1/68/16 vs the LA portfolio after LNS. The control arm (LA128 + 10 s LNS) saves 118 vs v18 but only 42 vs v19, on 14 IDs. | Single run; 14 IDs; wall-limited LNS | Own control (LA portfolio) | Defer constructor; confirm LA128+LNS member on fresh IDs | [M12](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7806975175) |

Earlier status: [status comment](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7808489473).

## 1. Improvements to verified solution quality
- **No new method improves quality at the method level.** But stored programs from this phase do beat v19 per puzzle.
- **Coordinator check: a per-puzzle best-of merge.**
  - **What was merged:** the per-ID minimum over v19, the M12 stored programs and every stored U7 program, each re-verified with `check_program`.
  - **Result:** **16 IDs improve, −53 instructions vs v19.** That is 42 from the M12 control arm (LA128 + 10 s LNS) and 11 from U7 alt-exact: scored_0357 256→253 and scored_0494 252→244.
  - **Implied total:** 151,941, against v19 at 151,994 and v18 at 152,146.
  - **Status:** these verified programs are available, not merged and not submitted. v19 stays on hold.
- **U7, the only positive signal against its own control.** All numbers below are on dev30.
  - **Main result:** with the solver's pool-96 retry applied to both arms, joint exact selection gives −50 (−0.8%), 18/15/4 per ID. That retry rule was chosen post hoc.
  - **Where both programs fit 48 registers exactly:** −24, 13/14/1.
  - **Raw total:** flat, because a 48-register fallback cost 10–56 instructions on 3 IDs.
  - **After 10 s LNS:** most of the gain disappears.
  - **v18, information only:** two raw verified programs are below v18 (scored_0357 −3, scored_0494 −8).
- **M12 control arm (LA128 + 10 s LNS):** 118 below v18 on dev80, but only 42 below v19, on 14 IDs. That is a portfolio member to confirm, not a new method.
- **U4:** 0 improvements on dev30. It works as a repair pipeline (−10,555 on the sample submission), but our programs are already beyond its reach.

## 2. Improvements to exact proof capability
- **U4 proves infeasibility at scale.** 23,595 overlap-repair cuts are proved infeasible on dev30 programs; 1,174 remain unknown. The certificate covers only those 23,595 cuts, not the whole move class.
- **U3 validates the slack bounds.** There are 0 discrepancies across 330,665 cuts, so the bounds can be used safely in proofs. Zero-slack closure adds no power beyond join3/join4.
- **U2 and U7 have exact selectors.** Both are optimal over the supplied candidate lists:
  - U7: 982/982 selection rounds match brute force.
  - U2: never worse than greedy.
  - This is optimality of a proxy, not a proof about the puzzle.
- **U6:** 0 discrepancies on negative controls, so the composed checker is sound. Its coverage is the issue.

## 3. Improvements to computational efficiency
- **Exact selection is essentially free.**
  - U7's exact selection takes at most 273 nodes per window.
  - U2's branch and bound is negligible next to generation.
  - So exact can replace greedy wherever selection is used.
- **Join throughput.** U3's join4 runs at 21,980 decisions/s (tiny instances). That supports join budgets 3–4 on real proof queries.
- **Earlier milestones:**
  - M10 subset dominance gives −7 to −15% expansions and about −3% CPU (opt-in).
  - The M11 tiny exact bridge runs at 9.5× the start arm's decisions per CPU-s.
- **Not efficient:** U6 at hmax 3–4 needs more than 25 GB, which is infeasible. U7's alternatives cost about 1.2× CPU.

## 4. Negative results and likely explanations

| Result | Likely explanation |
|---|---|
| U1/U6: real pairs and cuts have no alternative plans for all obligations | Generation from the start states (the fixture contract: self-contained from S) is too narrow. The bottleneck is coverage, not selection. Deeper generation (hmax 3–4) runs out of memory. |
| U4: 0 feasible repairs | Current programs are tight for overlap repair on the 23,595 proved cuts; 1,174 unknown cuts are unresolved. |
| U5: bidirectional meets don't pay | 96% of meets are intrinsically too costly. The live filter misses replayed wins, but almost none beat the final result. |
| U3: projections don't pay | Zero-slack closure is already implied by join3/join4. |
| U7: raw total flat; greedy selection inert | (1) Allocation variance (up to 56 per ID) swamps the 1–5 per ID selection effect. (2) split_beam's own plan already has the fewest writes against more than 99% of alternatives. (3) K above 8 adds nothing. (4) Targets in a window share a pool, so they can't reuse each other's outputs. |
| M12: shared-helper constructor loses after LNS | LNS recovers most constructor differences. The constructor adds no structure LNS can't find. |

## 5. Recommended next research directions
Ordered by expected value per CPU. None has been run.
1. **Fresh-ID confirmation of the LA128 + 10 s LNS portfolio member** (M12 control arm), plus the two-seed LNS portfolio.
   - v19 differs from v18 on only 16 IDs, all already harvested. So on fresh IDs the baseline is effectively v18, where this arm saved 118 on dev80.
   - The 42 vs v19 is the residual on IDs that were already harvested.
   - This is the closest thing to a scalable gain.
2. **The 48-register allocation is now the main lever.**
   - In U7 and in the control, plans with fewer values than v18 fail to fit exactly (scored_0357, scored_0494).
   - Next steps: an allocation-aware tie-break in plan selection, and a better fallback than Belady with rebuilds.
   - Measure against the matched control, split by whether the program fits exactly.
3. **U7 confirmation on fresh IDs.** alt-exact K=8 vs control, both with the pool-96 retry, at matched CPU; the pool-96 rule was post hoc.
4. **Change the generation fixture contract (U1/U6).** Allow generation seeded from the current program's values instead of only from S, so that real cuts have alternatives. Keep memory bounded rather than raising hmax.
5. **Join budgets 3–4 on real proof queries.** Use U3/U4 to extend infeasibility certificates.
6. **Prefix trimming (U5) as opt-in,** with a fresh-ID check.

**Not pursuing:** greedy alternative selection, slack projections, live bidirectional ranking tuning, hmax 3–4 integration.

The orchestrated phase stops here. All worker branches are pushed (`pulse/u1-families` … `pulse/u7-sb-alternatives`). No merges into the PR branch, no default changes, no submissions.
