# pilot2 (owner next steps, issuecomment-7817801760): consolidated report

Coordinator report, 2026-12-17.

**Basis**
- Spec: `docs/plans/pilot2_spec-7817801760.md`.
- Owner answers: issuecomment-7819975620.
- Manifest: `docs/plans/pilot2_manifest.json`, hash `07e4e410adfb6e1c`. Brief: `docs/plans/pilot2_BRIEF.md`.
- Base: `pilot/integration` @ `a80daa0`, then `pilot2/manifest` @ `1d770db`.

**Integration**
- Branch `pilot2/integration` merges S, D2 and I.
- Test suite: 239 passed and 3 skipped under the system Python. The DAgger tests need the venv; there, 12 passed.

**Not done:** no default change, no Kaggle submission, no full-dataset run. The reserved 100 IDs were not touched; no reserved ID appears in any worker's data.

**Sign convention:** + means longer.

## Comparative table

| | S: allocation 2×2 (§1) | I: fresh incidence (§1) | D2: DAgger replication (§2) |
|---|---|---|---|
| Branch @ SHA | `pilot2/s-alloc2x2` @ ca4d218 | `pilot2/i-incidence` @ 0876386 | `pilot2/d2-dagger-rep` @ 28b5191 |
| Denominator | c14 (14 dev30 IDs, 6 stressed), seeds 0 and 1. Gated rest23: 3 informative IDs run with LNS, 20 structural ties not run | 40 predeclared IDs outside dev30, dev80 and the reserved set (8 previously evaluated elsewhere) | 12 practice validation puzzles, seeds 0 and 1 (same puzzles in both seeds) |
| Primary comparator | B−A: anchor with R8 vs anchor with `squeeze` + cond96, after identical 10 s LNS | `squeeze` vs R8 on the identical K=128 pool | DAgger vs Static (own equal-budget control) |
| Verified result | identical-LNS B−A −16.5 (3/9/2, CI [−42, +1]); equal-CPU −17.0. All of it from 0357 and 0494, where A switched to the K=96 DAG. Same-DAG reordering: 0 after LNS | non-exact anchor 1/40, U7 1/40 (Wilson [0.4%, 12.9%]); R8 0/40 and 0/40; 43 rebuild instructions removed | seed 0: −25. **Seed 1: 0** (identical actions on 12/12). Under R8 rescoring: −23 and 0 |
| Runtime | pre-LNS CPU A 131.6 vs B 100.4 (−24%) on c14; gate clause 2 false | allocation about 0.04 s per constructor in total | replay 224.8 CPU-s |
| Missing | D−B and per-cell totals on 20 rest23 IDs; no-retry LNS control | U7 and anchor not separable (one event each) | R8-repriced teacher (on hold); more puzzles and seeds |
| CPU (budget) | 3,953 (2,700 + 2,000 gated): c14 1,723; expansion **2,230, about 230 over its separate 2,000** | 580 (1,200) | about 730 (1,800) |
| Decision | narrow, unconfirmed gain from avoiding the retry; runtime saving reported separately; no default change | descriptive only | **not replicated**, underpowered; retraining stays on hold |

## Findings

### Allocation (S and I)

**1. Scheduling alone does not survive LNS.**
- R8 reorders the same 128 DAG on 0447, 0759, 0446 and 0856. Before LNS this gives large gains (B−A −54 across c14).
- After LNS the difference is 0.0 on c14 and +1.0 on rest23. `value_lns` works on the DAG and sheds rebuild writes once it improves.

**2. What survives is retry avoidance.**
- On 0357 and 0494, cond96 replaced the non-exact 128 program with a K=96 DAG. R8 kept the exact 128 DAG, which LNS improved further (−8.5 each, seed mean).
- The only out-of-sample case of this class, rest23's 0992, gives −0.5. The expansion does not confirm c14.
- Noise for comparison: 48 matched repeat 10 s runs differ by a mean of 1.2 and at most 6 per run.

**3. Fresh incidence is low.**
- Width-128 allocation under `squeeze` is non-exact on 1/40 IDs per constructor, against 8/37 on dev30. The fresh rate, not dev30, is the basis for extrapolation.
- Post-hoc sensitivity requested by the owner (existing rows only, not for promotion): without the 8 IDs evaluated in earlier experiments (`subsets/untouched160.csv` / M9: 0321, 0331, 0519, 0587, 0727, 0812, 0915; `report/dagger.md`: 0513), the rate is anchor 0/32 and U7 1/32.
- All 40 IDs are now exposed.

**4. Runtime.**
- B avoids K=96 builds: −24% pre-LNS CPU on c14, a pressure-enriched sample. At about 2.5% fresh incidence the saving is proportionally smaller.

**5. Robustness.**
- R8's two code nits are fixed (`34f3a26`): empty and incomplete order lists are handled, and a failure returns the verified `squeeze` baseline with a `failed` flag.
- The dev30 rerun is unchanged (81 rows, 0 differences).

### DAgger (D2)

**6. The seed-0 advantage did not replicate.**
- In seed 1, DAgger and Static chose identical actions on all 12 validation puzzles.
- The seed-0 effect was two argmax flips just above 0.5 (0113 p_B 0.673, 0149 0.522); in seed 1 those probabilities were 0.075 and 0.027.
- The arms share most states (seed 1: 14/16 labelled, 48/48 validation), so the treatment contrast is small.

**7. Allocation confounded the earlier reading.**
- Under R8, practice_0121's student vector goes from 275 to 256, so BC and Static are no longer worse than the anchor.
- DAgger's 0113 gain (277 vs 297 under R8) is real but rests on one puzzle and one seed.
- The expert labels were priced under `squeeze`; 0121 shows a label can flip sign. This argues for the R8-repriced teacher, which stays on hold as a separate step.

**8. Where the signal lies.** Late-round expert deviations are rare and small (3 per seed, size 1–3). The signal is at rounds 6 and 12. Only 12 of 59 labels are non-anchor.

### Generation (§3, no run)

**9. qr changed no commitments.** In G's existing data, qr proposals entered a compatible window at 10 of 64 bundle states and were selected 0 of 9 times on train. By the spec's own condition, no downstream screen.

## Process notes and deviations

- **S budget.** The expansion used 2,229.7 CPU-s against a separate 2,000 limit. About 1,084 CPU-s was a numba warm-up on hard puzzles; real build CPU was 538. S treated the allowance as pooled. This is recorded as an overrun.
- **S amendments.**
  - `709fe58`, before any LNS: makes gate clause 2 concrete as measured CPU, adds a descriptive split and the LNS start check.
  - `8d3c5e3`, after the c14 results and after reading the rest23 pre-LNS builds: restricts LNS to the 3 IDs with B≠A or D≠C. This applies the frozen structural-tie rule.
- **S equal-CPU reuse.**
  - Jobs are keyed on (entering sha, allocated seconds, seed), with seconds rounded to 0.5 s before any LNS.
  - 30 of 56 cells reused the identical-LNS run (14 were their puzzle's most expensive cell; 16 had a gap that rounded to 0).
  - 9 same-program pairs on 3 puzzles had different budgets and ran separately.
- **D2.** Seed-1 demo labels were copied from seed 0 (the expert does not depend on the seed). The seed-0 test refits from committed demos; it does not re-collect them.
- **Coordinator corrections already posted.**
  - The anchor's 0113 is "no fit found by R8's heuristic", not "cannot fit".
  - "Every learned arm is longer than the anchor without 0113" holds only under `squeeze`.
- **Trailers.** Worker commits carry the trailer from each worker's own session reminder, as this wave's brief requires.

## Rule for future holdouts (owner)

Before sampling any independent holdout:
1. Freeze the union of all historical evaluation manifests, including dev30, dev80, `subsets/untouched160.csv`, the IDs in `report/dagger.md` and this wave's 40.
2. Document the exclusions.

## Recommended next steps (none run)

1. **Anchor-128, no retry, with LNS.** A direct control of whether skipping cond96 is the whole R8 effect after LNS.
2. **Any allocator default decision** should be judged on a fresh holdout built under the rule above, with matched-time and matched-CPU reported separately. R8 is safe as an opt-in (never longer before LNS; failures fall back).
3. **DAgger.** Reprice the teacher under R8, then retrain with identical expert budgets. Use at least 24 puzzles per round and 3 or more seeds, with puzzles resampled. Show the early-round signal is learnable before any scale-up. On hold until the owner asks.
4. **Generation.** Chain stays deferred. qr gets no screen, because it changes no commitments.

## PR #1 comments for this wave

| Comment | Content |
|---|---|
| issuecomment-7818985944 | start, scope, budgets, gate |
| issuecomment-7819368998 | I |
| issuecomment-7819589053 | D2 |
| issuecomment-7820061867 | acknowledgement of the owner's answers |
| issuecomment-7820844135 | S |
