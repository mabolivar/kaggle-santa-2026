# Night + Dec 18 consolidated report (PR #1)

Window: night lanes from about 02:50 UTC; Dec 18 lanes 04:17–05:18 UTC. All authorized work finished before the 15:40 UTC admission cutoff. No compute is running.

Every lane was frozen before its outcomes and verified by the coordinator from a clean `git archive` export, replaying every saved program with `check_program`.

## Lanes

| Lane | Branch @ head | Coverage | CPU-s (ledger) | Verdict / stop reason |
|---|---|---|---|---|
| J two-stage | night/two-stage @ 945acc7 | 9/9 | 3,118.8 | STOP (closed 7829880754) |
| F frontier | night/frontier @ 8211efe | 3/3 | 219.1 | Diagnostic: 136 out-of-pair states |
| P whole-puzzle Pulse | night/pulse-whole @ 131c50b | 9/9 | 5,521.6 / 7,200 | Score 0. L 317→330; proof research only (7830437933) |
| B R0 on exposed c14 | night/r0-portfolio @ 6168517 | 28/28 pairs | 5,159.6 / 9,000 | ADVANCE, proposal only; R0 kept as a portfolio component (7830270214) |
| S selection for LNS | dec18/select-lns @ ee010eb | 27/27 | 1,747.2 | Diagnostic gate passed; closed, selection alone unresolved (7830632600) |
| V discarded openings | dec18/discarded-value @ 587ca2b | 184/184 states | 2,210.4 | W gate failed; closed; 0075 post-LNS incomplete (7830945672) |
| U4 larger cuts | dec18/u4-larger-cuts @ 7214e9f | 9/9 | 5,520.5 | Repair 0 vs LNS 9; retired (7830390450) |
| G R0 generalization | dec18/r0-generalize @ 6b1c4af | 0 (skip) | ≤120 (audit estimate) | SKIP: 0 eligible; generalization untested (7831049888) |
| W widening | — | not started | 0 | Skipped: V gate failed |

Total ledgered CPU across these lanes: about **23,618 CPU-s**.

Pool construction for S (2,190.3 CPU-s, from J's records) is not recharged. Small unledgered helper calls are disclosed in each lane's results file.

## Claims, kept separate

### Verified full portfolio
- Unchanged at **151,941**. Nothing was submitted, and no default was changed.
- The target is ≤136,746, which is 15,195 writes away.
- Do not subtract exposed-subset savings from the portfolio total (7830270214).

### Exposed c14 subset (14 IDs)
- **Comparison subtotal 2,275**, against v19b 2,331 and best pre-existing 2,311.
- 36 new writes are saved over the pre-existing rows: R0 rows 26, restart-control rows 10.
- These come from selection over up to four runs per ID. They are not a method effect.
- Ledger: `docs/plans/night/c14_ledger/` on night/r0-portfolio.
- The other 986 rows were not opened.

### Practice
- **P** certified lower bound vs incumbents on the nine J parents: 330 ≤ optimum ≤ 1,655.
- **U4** replayed starts total 1,528 on the same nine, leaving a gap of 1,198 to the lower bound; the 127-write difference from 1,655 comes from existing incumbents. P is credited 0.
- **S:** the combined probe-then-continue procedure beats shortest-first by 7⅓ (0.48%).
- **V:** the outside openings lose after LNS (+1.67 aggregate).
- **U4:** the repair arm saved 0, against 9 for LNS. By length, repair minus LNS is **+9** (1,528 − 1,519); the −9 shown in the U4 post is the savings advantage (correction per 7838661191).
  - Practice upper bound on the nine parents, from the four verified LNS improvements: **1,519**, which leaves **1,189** to P's 330 lower bound. P's frozen numbers (330 ≤ optimum ≤ 1,655; U4 starts 1,528, gap 1,198) are kept separately above.
  - 351 queries: 100 proved (all k≤2), 0 of the 238 k=3/4 queries resolved.
  - Coverage of the 1,102 ceiling: 484 instruction IDs touched by an attempted cut, 179 by a resolved cut.
  - The remaining cuts are not claimed infeasible.
- **G:** under the approved exclusions there are no eligible parents. The 47 IDs under a broader reading are in chat-era logs; their sha256 values are in G_skip.md.

## Missing rows and exceptions
- **V 0075 post-LNS:** CPU-short, because U4's setup tests shared core 0 at 04:22–04:36 UTC. Marked incomplete, not rerun.
- **P ledger:** the start time is corrected by an appended line. Work began at 02:52 UTC.
- **G** has no evaluation rows, by decision.
- **W** has no rows, by gate.
- **Status script fixes:**
  - The free-core checker counted itself as busy. Fixed to ignore processes under 10 s.
  - The status script did not read U4's `cpu` field, then double-counted it via `parent_done` events. Fixed; U4 is 5,520.5.

## Next bottlenecks (no work queued)
- **R0:** size of the effect, then seed variance.
- **Pulse:** needs a structurally stronger admissible bound, validated on tiny exact optima.
- **U4:** exact k=3/4 search does not finish within 10 s on 100–250-value boundary pools.
- **S:** the ablation that would separate selection from the probe structure is defined in 7830632600 but not queued.

## Closeout (7838661191)
- The queue is closed. No rerun, scored access or compute is dispatched.
- Both R0 and restart winners are retained in the exposed ledger. The 36 new writes there do not establish a portfolio-wide rate.
- A future proposal is recorded in `docs/plans/wave6/owner-comment-7838661191.md`. It is not queued: repair-first search for k=3/4 cuts, built on an arithmetic-relation index, a helper ranking and backward/forward shared derivations.
  - Validation first, on planted compressible cuts and tiny optima.
  - Then a comparison against LNS at equal total CPU.
  - Gates: replayed wins, ≥10% aggregate savings, and a positive advantage without the largest winner.
- The DAgger handoff (7838745938) is recorded in `docs/plans/wave6/owner-comment-7838745938.md` and is not dispatched.
  - The R2.2 two-decision formulation is closed. Learner recovery remains untested.
  - Proposed next test: measure whether a capable teacher can recover from the learner's own committed mistakes on practice development parents, before any further training.
  - Gate before fitting: reproducible natural recoveries on ≥3 puzzles, and positive held-back-seed savings without the largest winner.
