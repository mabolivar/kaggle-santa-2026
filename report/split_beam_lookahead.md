# split_beam with one-step look-ahead across targets

Date: 2026-12-16. Code: `src/santa/split_beam_la.py` (a separate module; `split_beam.py` is not changed and the
defaults are untouched). It is not registered as a policy, because it failed the kill criterion. Nothing was submitted.

## Method

The constructor is the same as `split_beam.construct`: K = 128 pool, E1/E2, residual beam, narrow pricing of
every remaining target each round, and cheapest-first order. What changes is how the plan to materialise next
is chosen:

- **Candidates.** The 2 cheapest targets by narrow price. For each, up to 2 distinct width-8 plans whose cost is
  within +1 of that target's best plan (`plan_alts`, a copy of the beam that keeps completions inside the
  slack). Plans are deduplicated by the set of new values they create. That gives up to 4 candidates per round.
- **Pricing against an overlay (no rebuild).** Each candidate is materialised on a shadow copy of the defs, which
  gives its new values N. The current M and A arrays are overlaid with:
  - N at cost 0;
  - N ∘ V and N ∘ N at cost 1.

  There is no E2 delta and no `build()`. Building is 74% of the baseline runtime, so a rebuild per candidate
  would cost 4–5×. The overlay has its own memo and is never materialised.
- **Score.** Every other remaining target is re-priced on the overlay with the round's narrow beam (width 2,
  nprod 3). The candidate's own target, and any target that N already contains, are skipped. The score is
  own cost + λ · Σ estimated cost of the other remaining targets, and the lowest score is materialised.
  - Plans for the **same** target are compared on the same set of remaining targets.
  - A candidate for target B is charged λ · price(A), and a candidate for A is charged λ · price(B).
    So between targets, the cheapest-first preference is scaled by about (1 − λ).
- **When it runs.** Look-ahead is skipped when the cheapest plan costs ≤ 1 or only one target is left.
  λ = 0 reproduces `split_beam` exactly: 6,901 on the 30-puzzle subset, the same per puzzle as `rL.json`.

## Results: raw, the 30 hard puzzles (report/split_beam.md subset), K = (128, 96)

Every configuration ran in this session under the same load: 2 workers of mine plus another agent, load ≈ 4.
The baseline is the λ = 0 rerun.

| variant | raw total | vs baseline | W/L vs baseline | values planned @K128 | exact squeeze | s/puzzle | per-puzzle min(base, this) |
|---|---:|---:|---:|---:|---:|---:|---:|
| split_beam (λ = 0, rerun) | 6,901 | | | 6,865 | 27/30 | 18.1 | |
| look-ahead λ = 0.2 | 6,879 | −0.32% | 17/13 | 6,829 (−0.52%) | 25/30 | 32.8 | 6,827 (−1.07%) |
| look-ahead λ = 0.4 | 6,905 | +0.06% | 12/15 | 6,861 (−0.06%) | 25/30 | 34.6 | 6,832 |
| look-ahead λ = 0.7 | 6,969 | +0.99% | 9/19 | 6,907 (+0.61%) | 24/30 | 34.8 | 6,870 |

On average, look-ahead changes the cheapest-first choice in 18–24 rounds per puzzle.

## Verdict: kill criterion met, stopped

No λ is ≥ 1% better than the baseline on raw score.

- **λ = 0.2 is the best, at −0.32% raw** (−0.52% values planned), with W/L 17/13. That is within the noise
  seen for the learned cost-to-go (±0.2–0.4%).
- **The result gets monotonically worse as λ grows.** There are two possible causes, and this experiment did
  not separate them:
  - the look-ahead estimate is a poor guide;
  - the (1 − λ) scaling of the own-cost gap between targets lets beam noise flip the order. At λ = 0.7 only
    30% of that gap is left.
- **Squeezes get worse.** There are 1–3 more non-exact squeezes, because look-ahead materialises extra helpers
  "for the future" that are then live longer.
- **It costs about 1.9× the runtime.**

As a second lineage, the per-puzzle raw min(base, λ = 0.2) is 6,827 (−1.07%). The learned cost-to-go as a second
lineage gives the same: raw min(base, `rLearn`) = 6,829. The look-ahead itself adds nothing particular. No +30 s LNS run was done, because the gate
is on raw.

Why the look-ahead signal is weak (reading):

1. **The narrow price barely moves.** With 128 pool values and about 1 M E2 values, adding 5–15 new values
   with only their one-op closure rarely changes the narrow-beam cost of another target by a whole instruction.
   Most of the estimated Σ difference between candidates is beam noise, not sharing.
2. **The overlay is biased against the sharing that matters.** The overlay leaves out N ∘ E1, the E2 delta.
   That is exactly where a new mid-size value pays off for another target, as the B in A·B or A·(N ∘ v).
   Pricing it properly needs a rebuild per candidate, which is 4–5× runtime.
3. **The candidates are local.** They are the 2 cheapest targets and plans within +1. The direction review
   found that the excess is in helpers that serve a single target, and choosing among near-optimal *private*
   plans cannot create a shared helper. That needs a dedicated shared-helper step: pick H by how many remaining
   targets it brings within half their bits (split_beam.md "Not done / next"). Re-ranking as tested here
   (2 targets × 2 plans within +1, this scoring) did not produce one.

Per-puzzle raw (λ = 0 matches `rL.json` on all 30 ids):

| id | base | λ 0.2 | λ 0.4 | λ 0.7 |
|---|---:|---:|---:|---:|
| scored_0051 | 313 | 317 | 317 | 321 |
| scored_0218 | 332 | 331 | 317 | 337 |
| scored_0321 | 314 | 304 | 312 | 323 |
| scored_0263 | 270 | 271 | 268 | 273 |
| scored_0729 | 325 | 314 | 312 | 325 |
| scored_0982 | 308 | 306 | 309 | 310 |
| scored_0369 | 267 | 270 | 270 | 265 |
| scored_0269 | 310 | 324 | 325 | 314 |
| scored_0255 | 310 | 305 | 312 | 326 |
| scored_0094 | 289 | 284 | 279 | 287 |
| scored_0553 | 203 | 199 | 202 | 202 |
| scored_0683 | 166 | 163 | 161 | 162 |
| scored_0734 | 160 | 167 | 164 | 164 |
| scored_0076 | 172 | 161 | 161 | 163 |
| scored_0468 | 170 | 169 | 175 | 178 |
| scored_0920 | 162 | 164 | 164 | 164 |
| scored_0860 | 158 | 157 | 159 | 160 |
| scored_0703 | 187 | 188 | 193 | 193 |
| scored_0534 | 152 | 151 | 154 | 153 |
| scored_0565 | 238 | 235 | 237 | 239 |
| scored_0436 | 166 | 164 | 164 | 161 |
| scored_0667 | 185 | 187 | 188 | 182 |
| scored_0991 | 192 | 194 | 192 | 196 |
| scored_0257 | 224 | 218 | 219 | 221 |
| scored_0590 | 153 | 155 | 158 | 159 |
| scored_0148 | 196 | 193 | 196 | 196 |
| scored_0268 | 227 | 231 | 239 | 237 |
| scored_0159 | 254 | 255 | 262 | 255 |
| scored_0857 | 247 | 256 | 247 | 245 |
| scored_0119 | 251 | 246 | 249 | 258 |

The runner and comparison scripts are in `/tmp/claude-0/s/919499637705/scratchpad/sb/la_run.py` and
`/tmp/claude-0/s/919499637705/scratchpad/sb/la_cmp.py`. To call the variant:
`santa.split_beam_la.solve_la(puzzle, lam=0.2)`.
