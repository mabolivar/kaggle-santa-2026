# Pilot wave (issues #5–#8): consolidated report

Coordinator report, 2026-12-17.
- Plan: `docs/plans/2026-12-17-feat-parallel-dagger-allocation-plan.md`. Shared rules: `docs/plans/pilot_BRIEF.md`.
- Frozen manifest: `docs/plans/pilot_manifest.json`, canonical hash `a7aa78d8eb7b4b19`. D quotes the raw-file sha256 `250737e0f0253e80` of the same, byte-identical file.
- Base: `rank/integration` @ `2c0e60a` → `pilot/manifest` @ `6bb6cb3`.
- Integration: branch `pilot/integration` merges the four worker branches. The combined suite gives 230 passed and 2 skipped (D's test file skips without torch or gymnasium).

Nothing in this wave changed a default, submitted to Kaggle, ran on the full dataset, made a paid LLM call or overwrote existing weights. A coordinator scan of every worker data file found **0 of the 100 reserved IDs**.

Sign convention: **+ means longer** (worse); minus means shorter.

## Comparative table

| | D: DAgger (#5) | R8: fixed-DAG allocation (#6) | G: arithmetic generation (#7) | C: portfolio + LNS (#8) |
|---|---|---|---|---|
| Branch @ SHA | `pilot/d-dagger` @ 2937091 | `pilot/r8-schedule` @ 28224ad | `pilot/g-generate` @ bf71197 | `pilot/c-pipeline` @ 02cadd8 |
| Denominator | validation 12 puzzles, seed 0; effective 4 (8 have identical actions) | dev30, 37 IDs × 2 arms (9 distinct IDs change); plus 20 R5 fixtures and 7 R3 forks | train 24 and validation 12 | 14 of 37 dev30 IDs (6 stressed, 8 both-exact), seeds 0 and 1 |
| Primary comparator | own control: Static, equal-budget imitation | strongest previous control: cond96 (pool-96 retry after a non-exact 128) | own control: U7-exact without the family | strongest cost-matched control: anchor + cond96 + extra LNS time |
| Verified delta | DAgger − Static: physical −25 (3/8/1), **virtual −3**; DAgger − anchor −9, **+13 without 0113** | anchor −63 (7/29/1); U7 −49 (6/31/0); **pre-LNS only** | chain: train +3 (4/16/4), validation +7 (1/9/2); qr: 0 (0/24/0) | U7 − anchor: −19 after retry; −3.0 identical LNS (3/3/8); −8.5 equal CPU (7/1/6), CI [−56, +30] |
| Largest win / loss | 0113 −22 (allocation) / 0121 +16 vs anchor (allocation) | 0751 U7 −59 vs raw / 0968 +2 vs cond96 | 0091 −6 / 0060 +6 (train) | 0494 −14 / 0447 +9.5 |
| CPU used (of 1,800 s) | 1,109 (709 measured + 400 estimated) | 612 | ~940 | ~1,550 |
| Missing rows | seed 1; rounds 18 and 24 never chosen by a student; observation collisions not tabulated | LNS interaction; cond96 for the fixtures and forks; fresh-ID non-exact rate | qr not run on validation (protocol); peak live and rebuild counts not logged | `both` control; 23 dev30 IDs (~2,000 CPU-s); peak and rebuilds not logged |
| Outcome-blind commit | no (first commit contains results) | no; selection exhaustive, scheduler unchanged after first results | yes (3a3a589) | yes (869e8fb, 434d828) |
| Decision | **defer**: replicate before anything else | **advance to a matched with-LNS test**; no default change | **defer** (chain negative; qr not exercised) | **defer U7** (conditional on the old allocator) |

## Verified improvements

**Only one: R8's pressure-aware allocator (`rank_schedule.schedule_squeeze`).** Before LNS, it removes every rebuild write on all 15 non-exact dev30 programs, at about 0.3 CPU-s instead of 184 CPU-s of K=96 rebuilds.

How it was verified:
- The coordinator recomputed every headline row from the raw rows.
- The coordinator independently replayed `split_beam.construct(K=128)` + `schedule_squeeze` + `check_program` on 0968 (187 → 183) and 0494 (274 → 249). Both match R8's rows exactly.

It is **not** a verified score improvement:
- No LNS has been run on its output.
- An unmatched, post-hoc comparison with C's post-LNS finals is mixed: R8's pre-LNS output is already shorter on 4 programs and longer on 3.
- `value_lns` does not call `squeeze`; it has its own register-freeing scheduler and accepts only exact-fit moves. R8 therefore enters the pipeline as a better start point for LNS.

## Negative and null results

- **G, chain family.**
  - It passes the novelty bar (6 training puzzles commit a family recipe).
  - The recipes themselves are net +13 on train, and validation is +7.
  - The loss appears one round after the change: a locally cheaper commit leaves the arm behind at the next window.
  - Two virtual wins reverse through allocation (0012 and 0060).
- **G, qr family (null).** It changed 0 of 710 states. Bundles come from the most expensive targets, while the window holds the three cheapest, so it was not exercised. This is not evidence against shared-quotient helpers.
- **C, U7.**
  - The conditional retry recovers most of U7's 0751 allocation loss (+56 → +6).
  - LNS then shrinks the remaining gain from −19 to −3.
  - The equal-cost comparison is −8.5, CI spanning zero, and +5.5 without 0494.
  - In the both-exact stratum the anchor is better: +7.5 for U7 under identical LNS, CI [+1, +17].
  - LNS noise (13 of 28 longer runs were worse) is about the size of the effect.
- **C, M12 screen** (6 IDs; v18 incumbent plus LNS at equal CPU; information only): 1 win, 1 tie, 4 losses.
- **D, DAgger.**
  - The −25 vs Static is almost entirely allocation. On practice_0113 all arms have virtual length 277; DAgger's different round-12 decision gives a DAG that fits 48 registers (277), while the others need 22 rebuild writes (299).
  - On virtual length, DAgger − Static is −3.
  - R8's allocator does not recover the anchor's 0113 (299 → 297; peak 49 > 48), so the DAG choice matters there; R8's heuristic found no fit, but nothing is certified.
  - Students never deviate at rounds 18 or 24, where the direct expert gains (expert saves 24 on 4 puzzles, 4/0/0).
  - D's rejected proxy expert (bounded horizon) was worse than the anchor on 2 of 4 training puzzles.
- **R8 unknowns.** practice_0003 d27 alt1 (peak 49) and the anchor of practice_0113 (peak 49) remain non-exact. Neither is certified impossible, because the lower bound (7 to 14) is far too weak.

## Cross-pilot observation

Three verdicts depend on the old allocator (`squeeze` + Belady):
- C's stressed stratum: like-for-like with R8 on both arms, U7 − anchor is −36 (18/17/2). This is coordinator-computed, post hoc and pre-LNS.
- G's two reversed chain wins.
- D's physical-length labels and headline.

The allocator is the common factor. Any revisit of U7, chain or DAgger should use R8's allocator, and should report virtual and physical lengths separately.

## Computational cost

| Item | CPU-s |
|---|---:|
| D | 1,109 |
| R8 | 612 |
| G | ~940 |
| C | ~1,550 (row sum 1,197.6 + M12 288 + ~60 estimated) |
| Coordinator verification (two R8 replays on lane 3) | ~45 |
| Combined test suite (development cores) | ~170 |

The D venv (imitation 1.0.1, torch with CUDA wheels) is 6.2 GB on local disk and outside the repository.

## Limitations

- Every pilot is exploratory: one or two seeds and 12 to 37 puzzles.
- dev30 has been seen before, so R8 and C results are diagnostic only.
- Practice puzzles barely stress 48 registers (1/36 non-exact), while dev30 does (8/37). The fresh-ID rate is unknown.
- Commit trailers:
  - R8 and the first commit of C carry the Opus trailer from the brief.
  - D, G and the later commits of C carry Sonnet trailers from the workers' session attribution reminder.
  - Recorded as is; no history was rewritten.
- D adds 104 files, including `.pt` checkpoints and arrow scratch directories, each under 1 MB.
- Code nits in R8, for whoever integrates it:
  - In the exact branch, a `check_program` failure raises instead of falling back to `base`.
  - `pressure_orders` calls `min()` on an empty list if the first order is incomplete.
  - Only `list-pos` was ever needed.

## Recommended next steps (none run)

1. **Matched with-LNS test of R8.** Both arms start from `schedule_squeeze` output, with identical LNS seeds and time, on the C subset. Report virtual and physical lengths separately.
2. **Fresh-ID non-exact rate.** A cheap count of how often K=128 allocation is non-exact on unseen IDs (not the reserved 100). This decides whether R8 matters at scale.
3. **Re-run C's U7 comparison with R8's allocator.** Include the `both` control and the 23 missing IDs only if step 1 is positive.
4. **DAgger replication.** Seed 1 and more puzzles. Allow late-round decisions. Have the expert label on virtual length plus R8 allocation.
5. **Generation.** Price a committed action together with the next window's re-optimisation. Restrict chain to multiplicative, shared and mixed puzzles. Test qr where bundles meet the window.
6. **Exact topological search near the register limit**, to separate "unknown" from "certified miss" for R8's two remaining cases.

## PR #1 comments for this wave

| Comment | Content |
|---|---|
| issuecomment-7815606809 | Plan |
| issuecomment-7816758058 | R8 |
| issuecomment-7816758678 | G |
| issuecomment-7816759261 | C |
| issuecomment-7816982462 | D |
