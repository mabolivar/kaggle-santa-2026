# Pilot 3 (issuecomment-7821674368): consolidated report

Coordinator report, 2026-12-17.

**Basis**
- Plan: `docs/plans/2026-12-17-feat-pilot3-retry-teacher-generators-plan.md`, copied from docs commit `7381ea7`.
- Manifest: `docs/plans/pilot3_manifest.json`, hash `39b05cb02807b42c`. Brief: `docs/plans/pilot3_BRIEF.md`.
- Base: `pilot2/integration` @ `4f6f26a`, then `pilot3/manifest` @ `d1e1732`.

**Integration**
- Branch `pilot3/integration` merges N, D3 and G2.
- Test suite: 262 passed and 3 skipped under the system Python. The DAgger tests need the venv; there, 18 passed.

**Conduct of the wave**
- No reviewer workers.
- Every worker stayed under its hard cap, with no transfers.
- Not done: no default change, no submission, no fresh or new IDs, no use of the 40 incidence IDs. The reserved 100 IDs were not touched.

**Sign convention:** + means longer; seeds are averaged per puzzle.

## Paired table

| | N: no-retry control (#6, #8) | D3: teacher repricing (#5) | G2: new generation (#7) |
|---|---|---|---|
| Branch @ SHA | `pilot3/n-retry` @ b4ff76f | `pilot3/d3-labels` @ d659b6f | `pilot3/g2-generators` @ f6cefe6 |
| Denominator | 14 of 14 c14 IDs, seeds 0 and 1, 0 missing | 59 of 59 labelled training states, 12 puzzles, 0 unreconstructible; plus 2 validation case studies | 24 train puzzles (gate); 12 validation puzzles (S, P) |
| Matched control | arm N (`squeeze`, no retry) for R; arm A for N | old squeeze expert, replayed: 59/59 match the recorded values | control under identical R8 allocation |
| Primary delta | R−N: identical-LNS +1.0 (2/9/3); matched-CPU −2.0 (3/11/0, CI [−4.5, 0]) | 1 strict reversal (practice_0012, round 18); 3 of 59 states change cost; rounds 6/12 unchanged | A: 3 of 24 puzzles changed (gate fails). S: +4 (2/6/4) |
| Other contrasts | N−A −17.5 / −20.0; R−A −16.5 / −22.0 | non-anchor 12 → 13; ties 27 → 28; validation cases 3/9 reverse | P (pilot-wave chain): +7 (1/9/2) |
| Largest gain / loss | R−N: 0968 −0.5 / 0494 +1.0 (identical). N−A: 0494 −9.5 / 0968 +1.0 | 0012 round 18 (244 → 233) | S: 0073 −4 / 0193 +4 |
| Without largest win | R−N +1.5 / −1.0; N−A −8.0 / −10.5 | — | S +8 |
| CPU (cap) | 539.4 (1,800) | 557.0 (900) | 526 (900) |
| Decision | R8 rule met literally at matched CPU but within noise, so **inconclusive**. **N matches R and beats A → prioritise no-retry evaluation.** No default decision | **defer**: 1 puzzle, not observable before the decision | **defer** both; A stopped at the gate |

## Findings

1. **The pilot2 "R8" gain was retry avoidance.**
   - Dropping the conditional width-96 retry (N−A) accounts for it all: −17.5 with identical LNS and −20.0 at matched CPU. It sits on 0357, 0494 and 0968, where the retry swapped in a different DAG. It also saves 30.2 of 132.5 pre-LNS CPU-s.
   - Scheduling alone (R−N) is noise-sized. Its sign flips between designs, every gap is at most 2, and repeated 10 s runs differ by 1.2 on average.
   - The c14 IDs are exposed and only 3 of them carry the effect, so this is a hypothesis for no-retry evaluation, not a default.
2. **R8 hardly changes the expert's training labels.** It re-prices alternatives that were already rejected, and changes the preferred action on 1 state on 1 puzzle, in a late round. Its effect on the exposed validation cases (0113, 0121) argues for R8 as an evaluation allocator, not for relabelling.
3. **Neither generator idea is useful.**
   - The partner window rarely fires (17 of 710 states).
   - The one-step replanning price over-predicts its saving: 54 predicted, +4 realised. Its first action is 1–6 definitions longer than control's and stays behind.
   - Motifs for a future LLM-assisted generator are recorded in G2's results: joint partner and commitment actions, shared-residual helpers, a joint-DAG price.

## Deviations and disclosures

- **N** reused 142 of 168 LNS rows from pilot2. Reuse required the same puzzle, program sha, LNS configuration, seed, allocated seconds and LNS-behaviour source hash. Those rows have no stored programs, so they rest on pilot2's verified flag. Some R−N cells pair a cached R draw with a freshly measured N draw.
- **D3's replication threshold** (at least 3 puzzles with a strict reversal and an observation that can be told apart) is the worker's operationalisation, frozen in its protocol before outcomes.
- **G2**
  - Loosened A's eligibility (cost ≤ 1 → ≤ 2) after one profiling run, before the freeze.
  - Validation is not pristine for chain-derived proposals.
  - The shared-residual variant was not tested.

## Recommendations (none run)

1. **No-retry evaluation:** anchor K=128 with `squeeze`, no retry, against the retry, at matched CPU. Run it on a holdout built under the owner's rule: exclude the union of historical evaluation manifests before sampling.
2. **DAgger:** stays deferred. A future matched Static/DAgger comparison (resampled puzzles, 3 or more seeds) remains a proposal only.
3. **Generation:** no further screen of A or S.

The coordinator stops here and waits for the owner's next decision.

## PR #1 comments for this wave

| Comment | Content |
|---|---|
| issuecomment-7821712266 | starting protocol |
| issuecomment-7822177308 | N |
| issuecomment-7822259756 | D3 |
| issuecomment-7822372932 | G2 |
