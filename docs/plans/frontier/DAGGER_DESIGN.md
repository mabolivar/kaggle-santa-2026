# DAgger builder: action space and training design (24 Dec)

Goal: better starting programs for long puzzles (140+ writes), judged by length **after** a fixed short cooling. Own work only: public
programs are used here to measure coverage, never as training data, teachers or starts.

## 1. What we measured (`scripts/dagger_action_check.py`)

The builder solves one target at a time, backwards: `n = a +- x`, `q*a +- r`, doubling or +1, with `a` already owned. Programs were replayed
cheapest target first; "harder" steps are those not reachable in one operation. Six random unsealed puzzles per length group (four for the raw builder).

| Program | Harder steps the builder cannot propose | In pi7's top 3 | In top 10 |
|---|---:|---:|---:|
| Raw pi7 output (control) | 0-1% | 88-98% | not measured |
| Our cooled programs | 45-53% | 42-47% | 46-54% |
| Best public programs | 44-46% | 46-51% | 52-56% |

- When a good step is in the action space, pi7 nearly always has it in its top 10. **The limit is the action space more than the ranking.**
- Caveat: our uncooled programs (after local search) score the same as the cooled ones (45-46%), so coverage alone does not separate good from bad.
- Easiest recipe of the harder steps, three puzzles per group: (A) one owned operand, any operation: 63-83%; (B) one operand one step away:
  12-20%; (C) both deeper: 4-19%. A+B covers 81-96%.
- Adding single helper values forwards is a poor first choice: at 190+ writes there are 12,000-18,000 candidates, and a simple feature
  (one-step completions of remaining targets) puts the good ones at a median rank of about 1,700-2,200, with 9-10% in the top 100.
- Helpers used by two or more targets at 190+: raw pi7 83%, cooled 62%, public 67%. More sharing is **not** what the long programs lack.

## 2. What the papers say

| Paper | Label | Learning problem |
|---|---|---|
| DAgger (Ross et al. 2011, Alg. 3.1) | expert's action in every state the learner visits | classifier; ranking is never mentioned |
| AggreVaTe (Ross & Bagnell 2014, sec. 2.2-2.3) | cost-to-go of tried actions | cost-sensitive classification, solved by regression or ranking |
| LOLS (Chang et al. 2015) | cost of one-step deviations, rolled out with a mix of reference and learner | cost-sensitive; can improve on a poor reference |
| Gasse et al. 2019 | expert's choice among a variable list of candidates | softmax classification; beat ranking (SVMrank, LambdaMART) in their tests, but with a different model too |

Our earlier rounds were AggreVaTe-style with a pairwise ranking loss over all labelled pairs.

## 3. Design

- **State.** Owned values, remaining targets, value limit. No registers: they are fitted afterwards (`solve_vr`, 128 virtual registers).
- **Decision.** Keep cheapest-target-first. At each open value `n`, choose one construction:
  1. owned operand, any operation, no size restriction: `a+x`, `x-a`, `a-x`, `a*x`, `x/a`. Values made earlier in the same round count as owned;
  2. `q*a +- r`, with `q` also rounded to neighbours;
  3. near-miss product `A*B +- r`, `A` one step away, `B` about `n/A`, small `r`;
  4. `A +- x`, `A` one step away.
  A cheap score keeps about 64 candidates; the learned score picks the beam of 3.
- **Learner.** One scorer shared by all candidates, softmax over the list. Start with the 19 linear features plus the new families; then a small
  network if the linear one stops improving.
- **Loss.** Do not learn a full order. Target weights proportional to exp(-(cost - best cost)/tau), so near-ties share credit and bad candidates
  are not ordered among themselves. The score still gives an order at run time, which the beam needs. Compare with the pairwise loss on the same data.
- **Teacher.** The teacher is weak on long puzzles: cooling hardly improves them. So use the LOLS form: deviate once, finish with the learner or the
  current builder, and compare total lengths from the same state. Do not copy decisions from cooled programs: hindsight labels made the
  policy worse before (+2.2%).
- **Loop.** Roll in with the learner, about 500 states per round, 8-10 candidates each, aggregate, refit, 10 or more rounds. Select on length after
  a fixed short cooling, on puzzles not used for training. Sealed ids stay out.

## 4. Order of work and stop rules

1. **Do existing pi versions give better starts?** Build with several, cool briefly, compare with cooling our current program.
2. **Wider actions, no training.** Same score, 12 medium and 12 long puzzles. Continue only if starts are at least 3% shorter after the same cooling.
   Also check how often the good step survives the cut to 64.
3. **One training round**, softmax against pairwise on the same labels.
4. **Full loop**, only if 2 and 3 pass, and only after asking (several hours).
