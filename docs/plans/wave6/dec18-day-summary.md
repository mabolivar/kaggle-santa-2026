# Dec 18 summary: what ran and what came out (PR #1)

**Headline:** the verified full portfolio is unchanged at **151,941**. The target is ≤ 136,746. Nothing was submitted, no defaults were changed, and no scored data was opened. Today's work was research: practice-set proofs, method comparisons and one learner pilot. Exposed-subset and practice numbers below are kept separate from the portfolio total.

## Morning queue (night lanes from about 02:50 UTC; Dec 18 lanes 04:17–05:18 UTC; about 23.6k CPU-s)
Full report: `docs/plans/dec18/consolidated-report.md`.

| Lane | What it tested | Result |
|---|---|---|
| J two-stage | Two-stage search on 9 practice parents | STOP |
| F frontier | Frontier diagnostic | 136 out-of-pair states (diagnostic only) |
| P whole-puzzle Pulse | Exact lower bounds on 9 parents | Lower bound raised from 317 to 330; no score gain |
| B R0 on exposed c14 | R0 restarts on the 14 exposed IDs | ADVANCE as a proposal only. Exposed subtotal 2,275 (v19b 2,331; best pre-existing 2,311). The 36 saved writes come from selection over runs, not a method effect |
| S selection for LNS | Choosing which cuts LNS attacks | Probe-then-continue beats shortest-first by 0.48%. Closed |
| V discarded openings | Reusing discarded openings | Gate failed: worse after LNS. Closed |
| U4 larger cuts | Exact repair of k=3/4 cuts | Repair saved 0 vs 9 for LNS. Retired. Practice upper bound 1,519 vs lower bound 330 |
| G / W | Generalization / widening | Skipped (0 eligible / gate failed) |

## Afternoon frontier queue (11:30–16:00 UTC)

### E: exact Pulse proofs, easy to hard (practice, 300 frozen instances)
- **Coverage:** 125 instances ran, plus 24 retries. **175 were deferred** when the owner drained E at 13:10 to free cores; they are not timeouts.
- **Proofs** (physical replay, L = U):
  - all 14 tiny whole puzzles;
  - **52 of 111** residual suffixes (47 first pass + 5 on retry).
- **By band:**
  - bands 0–2: 31 of 31;
  - band 3–4: 21 of 27;
  - band 5–6: 0 of 27;
  - band 7–9: 0 of 26.
- **Newly shorter, proven optimal:** practice_0175 (5 → 4) and practice_0103 (6 → 5). These are practice puzzles, so the portfolio is unaffected.
- **Limit found:** the search stalls about 3 helper depths short on residuals with roughly 30 live values. Longer budgets helped only in band 3–4 (5 of 11 retries proved).
- **Outputs:**
  - 195 certified transitions (148 train / 47 eval), sealed for the learner;
  - all certificates replayed independently;
  - one proof needed more than 300 s (0076@297 at 396 s).
- **CPU:** 25,801 s.

### X: exact search method comparison (18 frozen practice cases, cores 1–3)
- **Methods:**
  1. target-first search;
  2. bidirectional bridge;
  3. forward search plus the U7 pair bound.
- **Result:** **no method proved any of the 6 open residuals. No method advances.**
  - All three agree on the 11 easy common cases.
  - None lost a known proof.
- **Why:** at real value limits (1e11–1e18), exact backward enumeration is infeasible. Methods 1 and 2 could not reach the hard cases, and the pair bound applied to only one case.
- **Closed** by the owner. A future idea (exact four-write feasibility by index reuse) is recorded, not run: `proposal-four-write-feasibility.md`.
- **CPU:** 2,698.5 s.

### D: DAgger learner pilot (core 0, running until 15:50 eval; report by 15:57)
- **Setup:** a small neural ranking policy trained on E's 148 demonstration writes. A teacher corrects the learner's mistakes, measured with exact search.
- **First worked correction (forced probe):** the teacher found the optimal recovery after the learner's mistake. Write cost: +1 over the optimal path, recorded as **0 natural recoveries** and no write savings.
- **So far, unverified, from D's traces at about 14:50:** round 2; 52 episodes; 75 mistakes recorded, of which 31 natural; 1 natural recovery.
  - The gate needs natural recoveries on ≥ 3 puzzles and held-out gains. The final verdict is pending.

### Budget
E + X used about 28.5k of 47,520 CPU-s; about 19k remain unspent.

## Bottom line
- No change to the portfolio today.
- Exact proof works for small gaps but hits a hard depth wall at band 5+.
- The current exact search methods do not break that wall at real value limits.
- Whether the learner can recover from its own mistakes is being measured now. That is the main open question for turning proof work into portfolio savings.

## Planning recorded (not dispatched)
- `proposal-four-write-feasibility.md` (owner 7842530417): an exact four-write test for 0183@250 and 0040@177.
- `owner-comment-7844216570.md`: the **Anytime Pulse for shorter programs** plan.
  - Deep forward DFS with incumbent tail reuse and cheap completion, compared against beam and LNS at matched CPU.
  - Proposed ceiling: a 7,200 CPU-s screen on 12 practice training starts.
  - Owners: A (DFS), B (incumbent reuse), C (exact finish), D (controls).
  - Planning only. It needs a separate freeze with pinned IDs and commands before any run.
