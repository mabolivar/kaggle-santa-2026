# U7 results: split_beam alternatives + joint selection (stem `pulse_sbalt`)

Branch `pulse/u7-sb-alternatives`, based on the U6 merge of U1–U5 (b969514; base a55465e, solver baseline 93a4bc5).
Files: `src/santa/pulse_sbalt.py`, `scripts/pulse_sbalt.py`, `tests/test_pulse_sbalt.py`. The work is opt-in. No
`split_beam*.py`, core or default path was changed. split_beam, split_beam_la (`plan_alts`) and pulse_union
(U2 selector) are used only as libraries.

Manifest: `/home/user/wt/manifest.json`, which records:
- puzzles sha b0c70d84…;
- v18 sha 9df5e8b6…;
- dev30 sha 9807ee7a…;
- all 37 dev30 IDs;
- seed 0;
- 4 vCPU shared.

## Question and answer
**The question.** Does keeping K alternative split_beam plans per target, and choosing them jointly over a window
of upcoming targets, give shorter verified whole programs than split_beam's own one-plan choice at equal CPU?

**The answer on dev30 (37 IDs) is mixed.** The quality gain is real but small. Allocation noise hides it in the raw
physical total.

| Measure | Joint exact selection (alt-exact) vs control |
|---|---|
| Planned values (virtual) | Fewer on 18 of 37 IDs, more on 2 or 3 (−33 to −36 in total) |
| Physical length, IDs where both plans fit exactly | 13–14 wins, 1 loss (net −24 to −29) |
| Physical length, raw sum | Not reliably better: −7 / +9 / +6 for K = 4 / 8 / 16 |
| What drives the raw sum | Three IDs where the 48-register squeeze fell back to Belady with rebuilds |

With split_beam.solve's own pool-96 retry on non-exact squeezes applied to both sides (post hoc), alt-exact-K8 is
6,287 vs 6,337, W/T/L 18/15/4, at 1.21× CPU.

Greedy selection on the same lists does nothing useful. Its only effect is the per-target fewest-writes rule.

## Reproduce
```
taskset -c 0-2 python3 -m unittest tests.test_pulse_sbalt                       # 5 tests; full suite 146 OK
# main grid, chunked by ID (each chunk < 20 min), resumable:
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_sbalt.py run --ids <chunk> --out submissions/pulse_sbalt/rows.jsonl
# post hoc pool-96 retry for alt-exact-K8 on its non-exact squeezes:
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_sbalt.py p96 --arm alt-exact-K8
# identical value_lns, 10 s, after control and alt-exact-K8 (two halves of the ID list):
flock /home/user/wt/bench.lock taskset -c 3 python3 scripts/pulse_sbalt.py lns --arms control,alt-exact-K8 --secs 10 --ids <half>
python3 scripts/pulse_sbalt.py report        # tables below; re-verifies every stored program with check_program
```
Environment for all runs: `OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`.

The chunk lists are the dev30 IDs in manifest order, split greedily so that each chunk's control CPU is at most
55 s. There are 8 chunks; the exact lists are in `docs/plans/pulse_sbalt-data/chunks.txt`.
Commits: ab26e96 (code), 9f7e78c (results), then the reproducibility fix that adds the `diag` and `wsens`
subcommands.

Unlocked diagnostics (deterministic lengths and counts only; no CPU is reported from them):
```
taskset -c 0-2 python3 scripts/pulse_sbalt.py diag  --nalt 16 --out submissions/pulse_sbalt/diag.json
taskset -c 0-2 python3 scripts/pulse_sbalt.py wsens --nalt 8 --windows 2,4 --out submissions/pulse_sbalt/window_sens.jsonl
```

## Data (sha256)
Raw rows are in `submissions/pulse_sbalt/` (gitignored). The full rows file is 1.07 MB because it stores the
programs, so the committed copy drops `prog` and keeps the program sha.

| File | sha256 | Contents |
|---|---|---|
| `rows.jsonl` | bc18c7765358e0022009a88efe9eb8eec58bb28b3288bf7eb0087d9b92fe0387 | 303 rows: 37 × 8 arms + 7 p96 |
| `docs/plans/pulse_sbalt-data/rows_noprog.jsonl` | be784e0f8e5675133208f89fda84448fadec411a338619de09b33d8862a17184 | Committed copy of `rows.jsonl` without programs |
| `lns.jsonl` | f7ad45c6929da5209cd0ce48f65e96cb47737b13a9de8de0b5517a238add2944 | 74 rows |
| `window_sens.jsonl` | 47a7099d26eda455d7a25f7d3ef4cc172c6fdf2164d143525e6f7d18bf1f8824 | Unlocked; lengths only; no programs stored |
| `diag.json` | f94032521a075da4594202f7c1394d8797adaf53d79623ac346475a881986593 | Regenerated with the `diag` subcommand; includes the selector-vs-brute-force check |
| `report.txt` | eb17112441582322fafda2a4bb92855d4be476ef25010126b49c6bc93cb50675 | Full report output |

All files except the committed rows copy are copied as-is under `docs/plans/pulse_sbalt-data/`.

## Method
**Control: plain `split_beam.construct`, pool K=128, single pool, seed None, bits cost-to-go.** I did not use
split_beam_la, for three reasons:
- The alternatives are instrumented on the plain loop, and nalt=1 has to reproduce the control byte for byte.
  Through LA's overlay this would be hard to instrument.
- LA failed its own kill criterion: −0.32% raw at about 1.9× CPU (report/split_beam_lookahead.md).
- The "K" in split_beam is the pool size. The number of alternatives is called `nalt` here.

**The `construct_alt` loop.** It is a copy of construct's loop, with identical pricing, target order, bootstrap,
`touch` and eviction. In each round where the first target t's cost c > 1:
- **Window.** The window is t plus the next w−1 targets in split_beam's narrow-price order, with w=3. Each window
  target gets the plan construct would use for it now: the narrow price, then the width-8 re-plan.
- **Alternative list per target.**
  - Slot 0 is split_beam's own plan, the anchor. It is pinned there, which deviates from pure helper ordering, so
    that nalt=1 reproduces the control.
  - The other nalt−1 slots are distinct-value-set plans from `split_beam_la.plan_alts`: width 8, cost within 2 of
    its best.
  - They are ordered by fewest new helpers outside the puzzle's target set, then by writes, then by generation
    index.
  - New values come from materialising each plan on a shadow copy of `defs`/`pos`. Planning is never done on the
    shadow.
- **Selection.** The lists become a fixture-v1 object:
  - S = starts ∪ defs;
  - D = the window targets;
  - one plan per alternative.

  The object is validated and replayed by `pulse_union.load_fixture`. Options are built without incidental
  prefixes, so that a one-plan list returns its own plan; identical value sets are merged and dominated supersets
  pruned. Two modes choose from them:
  - **greedy:** U2 `greedy_select` in window order;
  - **exact:** U2 `exact_select` minimising the union of new values, node cap 200k, with the greedy result as
    incumbent so that ties go to greedy.

  Only t's chosen plan is committed. Alternatives are regenerated against the grown pool in the next round
  (rolling horizon).
- **Physical program.** `virtual_registers.squeeze` to 48 registers, then `verify.check_program` on the whole
  puzzle. A failure would keep the control program and be counted; none occurred.

**Arms:**
- control;
- alt-greedy at K = 4, 8, 16;
- alt-exact at K = 4, 8, 16;
- control-extra.

**Budget: every arm runs to completion and its measured end-to-end CPU is charged.** End-to-end CPU covers
construction, alternative generation, selection, squeeze and check, as process time on core 3 under the bench
lock. The cap was 600 s per arm per ID and was never hit.

| Arm | CPU, sum over 37 IDs | Relative to control |
|---|---:|---:|
| Control | 372 s | 1.0× |
| Alt arms | 435–449 s | About 1.2× |
| control-extra | 623 s | About 1.67× |

So control-extra is over-charged, not exactly matched. It is the control followed by a predeclared list of extra
runs (pool 96, 112, 144, then seeds 1–3), run while its cumulative CPU was below the maximum alt-arm CPU on that
ID. In practice this meant:
- 34 IDs ran one extra (pool 96);
- 2 IDs ran two (pool 96 and 112);
- 1 tiny ID ran none.

It keeps the shortest verified program. Its wall time was not recorded.

## Results

### Main grid (dev30, 37 IDs)
Lengths are virtual (planned values) and physical (verified instructions).

- Invalid rows: 0. Missing rows: 0. Fallbacks: 0. CPU-cap overruns: 0.
- Every stored program was re-verified with `check_program` and matched.

| Arm | Virtual sum | Physical sum | vs control W/T/L (physical) | vs control-extra W/T/L | Virtual vs control W/T/L | Non-exact squeezes | CPU s |
|---|---|---|---|---|---|---|---|
| control | 6,274 | 6,367 | – | 0/31/6 | – | 8 | 372 |
| alt-greedy K=4 / 8 / 16 (identical rows) | 6,259 | 6,374 | 6/26/5 | 5/22/10 | 8/26/3 | 8 | 442 / 443 / 449 |
| alt-exact K=4 | 6,240 | 6,360 | 15/16/6 | 15/14/8 | 16/18/3 | 8 | 445 |
| alt-exact K=8 | 6,238 | 6,376 | 17/16/4 | 17/14/6 | 18/17/2 | 7 | 449 |
| alt-exact K=16 | 6,241 | 6,373 | 17/16/4 | 17/14/6 | 18/16/3 | 6 | 435 |
| control-extra | 6,297 | 6,335 | 6/31/0 | – | 3/31/3 | 4 | 623 |

v18, for information only, is 5,957 on the same IDs.

The three greedy arms are identical on every ID. The greedy commit for t is just the fewest new writes among t's
options, so it ignores the window, and K beyond 4 adds nothing.

**Split by squeeze status (physical, vs control).** Results differ sharply between IDs where both programs fit
exactly and IDs where either squeeze was not exact.

| Arm | Both exact-fit: IDs | W/T/L | Net | Either non-exact: IDs | W/T/L | Net |
|---|---:|---|---:|---:|---|---:|
| alt-greedy (all K) | 29 | 4/22/3 | −6 | 8 | 2/4/2 | +13 |
| alt-exact K=4 | 28 | 12/13/3 | −22 | 9 | 3/3/3 | +15 |
| alt-exact K=8 | 28 | **13/14/1** | **−24** | 9 | 4/2/3 | +33 |
| alt-exact K=16 | 28 | **14/13/1** | **−29** | 9 | 3/3/3 | +35 |
| control-extra | 29 | 2/27/0 | −2 | 8 | 4/4/0 | −30 |

**Post hoc: the solve()-style pool-96 retry.** split_beam.solve runs pool 96 only when the pool-128 squeeze is
not exact. Here that rule is applied to both sides:
- The control's pool-96 run is taken from control-extra's first extra.
- alt-exact-K8 was rerun at pool 96 on its 7 non-exact IDs (`p96` rows).

| | Physical sum | W/T/L vs control (same rule) | W/T/L vs control-extra | CPU s |
|---|---|---|---|---|
| control, solve-style | 6,337 | – | – | 455 |
| alt-exact-K8, solve-style | **6,287** | **18/15/4** | 18/14/5 (6,287 vs 6,335) | 550 |

This rule was chosen after seeing the data. It mirrors the existing solve() default, but treat it as a hypothesis
for fresh-ID confirmation.

**Per-stage funnel (IDs).** The stages are:
1. IDs in the arm;
2. ≥1 round with >1 alternative;
3. ≥1 committed deviation from split_beam's plan;
4. virtual < control;
5. allocation and verification OK;
6. physical < control.

| Arm | Funnel | Rounds with alternatives | Mean options for t | Committed deviations | Rounds joint < greedy on identical lists (writes saved) | Max nodes | Non-optimal selections |
|---|---|---:|---:|---:|---|---:|---:|
| alt-greedy (any K) | 37 → 36 → 13 → 8 → 8 → 6 | 987 | 3.9 / 7.4 / 11.7 | 17 | 0 | – | – |
| alt-exact K=4 | 37 → 36 → 23 → 16 → 16 → 14 | 988 | 3.9 | 39 | 40 (48) | 23 | 0 |
| alt-exact K=8 | 37 → 36 → 24 → 18 → 18 → 15 | 988 | 7.4 | 45 | 48 (57) | 75 | 0 |
| alt-exact K=16 | 37 → 36 → 24 → 18 → 18 → 15 | 988 | 11.8 | 47 | 49 (57) | 273 | 0 |

The funnel ends at 14 / 15 / 15 shorter programs, while the W column of the main table says 15 / 17 / 17. The extra
wins skip the "virtual < control" stage: scored_0357 at every K (same value count, fits exactly where the control
does not) and scored_0446 at K = 8 and 16 (more values, shorter Belady program). This supports the reading that allocation, not
value count, drives much of the physical difference.

For greedy, the mean options for t are given for K = 4 / 8 / 16 in that order. The exact selector always finished
with a restricted optimum.

**Diagnostic: why the effect is small.** `diag.json` records the alt-exact-K16 trajectory over 37 IDs and 982
selection rounds. For the first target, the writes of each non-anchor alternative minus the anchor's writes are
distributed as follows.

| Writes vs anchor | −2 | −1 | 0 | +1 | +2 | +3 | +4 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Alternatives | 3 | 27 | 1,464 | 5,073 | 4,108 | 28 | 2 |

The window union with t pinned to its anchor exceeded the free optimum in 46 of 982 rounds (by 1 write in 40, by
2 in 5, by 3 in 1).

So split_beam's anchor already has the fewest writes against more than 99% of the alternatives generated (only 30
of 10,705 have fewer). Per round, the greedy arm's fewest-writes rule deviates from the anchor in 17 of 987
rounds. Joint selection pays only when
a plan that costs one or two more writes shares helpers with a window-mate. Window-mates are planned against the
same pre-commit pool, so they can share only E1/E2 intermediates, not each other's outputs.

**Window size (unlocked, lengths only, no stored programs, exact K=8).** These rows were not part of the declared
grid; w=3 remains the reported configuration.

| Window | Virtual | Physical | Committed deviations |
|---|---:|---:|---:|
| w=2 | 6,249 | 6,331 | 39 |
| w=3 (main grid) | 6,238 | 6,376 | 45 |
| w=4 | 6,228 | 6,354 | 53 |

A partial rerun of `wsens` from the committed script (30 of 74 rows, stopped early to save time) matched the
original rows exactly; the full rerun was not completed.

Virtual length falls steadily as w grows. Physical length does not follow, which is squeeze noise.

**Identical value_lns, 10 s (wall-time limited, seed 0), after control and after alt-exact-K8 raw, all 37 IDs.**

| | Control | alt-exact-K8 |
|---|---:|---:|
| Sum after LNS | 6,057 | 6,038 |
| LNS CPU | 370 s | 368 s |

alt-exact-K8 vs control after LNS: W/T/L 16/8/13. Because LNS is wall-time limited, these after-LNS lengths carry
run-to-run noise and are not exactly reproducible. They show that the raw differences largely wash out under LNS
(per-ID swings of −7 to +6). The comparison is not total-CPU matched: the alt arm had about 77 s more
construction CPU over 37 IDs before the identical 10 s of LNS.

### Worst counterexamples
In each case alt-exact-K8 has fewer virtual values than the control but a much longer physical program, because
its squeeze fell back to Belady with rebuilds.

| ID | Control (virtual / physical) | alt-exact-K8 (virtual / physical) | alt-exact-K8 at pool 96 | After the solve-style rule |
|---|---|---|---|---|
| scored_0751 | 238 / 238 | 235 / **294** | 244 | 244 vs 238, still a loss |
| scored_0447 | 255 / 258 | 252 / 274 | 264 | 264 vs 258 |
| scored_0992 | 296 / 307 | 293 / 317 | 293 | 293 vs 301, a win |

Two further notes:
- Greedy's worst ID is scored_0447: 274 vs 258, a non-exact squeeze. Its worst exact-fit loss is scored_0864:
  207 vs 202. Fewest-writes commits are myopic.
- The worst exact-fit loss for alt-exact-K8 is scored_0134: 32 vs 31.

### Marginal over v18 (information only; the decision is against the matched control)
- **Raw.** Two IDs are below v18, a total of −11.

  | ID | v18 | Raw result | Arm | Program sha |
  |---|---:|---:|---|---|
  | scored_0357 | 256 | 253 | alt-exact K=4, 8 and 16 | 34918092ad12480b… |
  | scored_0494 | 252 | 244 | alt-exact K=8 and 16 | f06ebdf909b06aa2… |

  Control, control-extra and solve-style control have none.
  - **scored_0357.** The control's virtual plan (253) is already below v18 but squeezes to 268. The alt DAG has the
    same 253 values but a different structure: after 3 committed deviations, 189 of its values differ from the
    control's. It fits exactly. This gain is attributable to allocation-friendliness, not to fewer values.
  - **scored_0494.** The gain is 249 → 244 virtual, and the alt plan fits exactly where the control does not.
- **After 10 s LNS.** The control has 4 IDs below v18 (−13); alt-exact-K8 has 7 IDs (−27):

  | ID | Saving vs v18 after LNS (alt-exact-K8) |
  |---|---:|
  | scored_0447 | 2 |
  | scored_0357 | 8 |
  | scored_0992 | 1 |
  | scored_0255 | 2 |
  | scored_0751 | 2 |
  | scored_0494 | 11 |
  | scored_0864 | 1 |

  These figures are noisy (wall-time LNS). The LNS programs were verified with `check_program` when they were
  produced, but only their sha was stored, so they cannot be re-verified from the rows, and a rerun of the
  wall-limited LNS will not reproduce them exactly.

## Correctness validation
- **nalt=1 reproduces the control.** For `scored_0134`, `0492`, `0021`, `0061` and `0461` (unit tests, both
  modes), and for `scored_0930` and `0275` (development gate, exact mode), `defs`, `pos` and the squeezed program
  are identical to `split_beam.construct(p, 128)`.
- **Every output verifies.** All arms in the screen were re-verified at report time, and the tests check K = 4
  and 16 in both modes on the 5 small IDs.
- **A hand-made window where joint selection beats greedy.** Greedy takes A with union 5; exact takes B+C with
  union 4.
  - This equals U2's independent `cartesian_reference` brute force (4).
  - A single-option list returns its own plan.
- **Determinism.** Two runs give identical `defs`, `pos` and stats.
- **Fixture validation.** Every selection round's fixture was validated and replayed by `load_fixture`, about
  1,000 rounds per arm, with no error.
- **Independent check of the window union.** `diag` recomputes every exact-mode selection round's optimum window
  union by an itertools brute force over the raw value sets (no U2 code) and compares it with the selector's
  result. There were 0 mismatches in 982 rounds (alt-exact-K16 trajectory, 37 IDs).
- No discrepancy was found.

## Result categories
1. **Verified solution quality.**
   - On IDs where both squeezes fit exactly (28 of 37), joint exact selection is a small, consistent gain: 13/14/1
     (K=8) and 14/13/1 (K=16) against the matched control. That is net −24 and −29 instructions, about −0.6%.
   - It does not show up in the raw physical sum because three non-exact squeezes lose 10–56 instructions each.
   - With the solve()-style pool-96 retry (post hoc), the sum is −50 (−0.8%), 18/15/4, at 1.21× CPU. It also beats
     the over-charged control-extra: 6,287 vs 6,335, at 550 vs 623 s.
   - Raw verified programs below v18 exist on 2 IDs (−11). That is information only.
   - No score claim is made. These are dev30 only and post hoc for the retry rule.
2. **Exact proof capability.** None.
   - Every exact selection was a complete restricted optimum: max 273 nodes, 0 timeouts.
   - That certifies only the window union over the supplied lists. It is a proxy, not a bound on programs.
3. **Computational efficiency.** Alternatives plus selection cost about +18–20% CPU over the control, mostly
   `plan_alts` and shadow materialisation for 3 targets per round. Exact selection itself is negligible
   (≤273 nodes).
4. **Negative results and likely explanations.**
   - **Greedy on alternatives is useless.** It is 6/26/5, the same for every K. split_beam's beam plan is already the
     fewest-writes plan for its target in more than 99% of alternatives (see the diagnostic table). The few
     fewer-writes alternatives it takes are myopic.
   - **K beyond 4–8 adds nothing.** The useful alternatives are the +1 or +2 write plans that share helpers. Larger
     lists add more plans that share nothing.
   - **Virtual gains do not transfer reliably to physical length.** The squeeze is exact or Belady. A
     different DAG with fewer values can lose 10–56 instructions when it spills, or gain 15 (scored_0357) when it
     fits. Squeeze variance (up to 56 on one ID) dominates a selection effect of 1–5 per ID.
   - **The rolling window is weak by construction.** Window-mates cannot use each other's outputs, because all are
     planned on the same pre-commit pool, so only shared E1/E2 intermediates count.
   - **Gains largely wash out after 10 s LNS.** The sum is −19 but W/T/L is 16/8/13.
5. **Recommended next step.** This is a continue, as an opt-in constructor option, gated on fresh-ID confirmation.
   - Run a fresh-ID (non-dev30) confirmation of alt-exact (K=8, w=3) against control, both with the solve()-style
     pool-96 retry. Charge equal CPU, and report results split by squeeze status. I did not run this, per
     instructions.
   - Make the selection allocation-aware: check whether a committed deviation increases peak liveness, or prefer
     the alternative whose new values die sooner. The biggest losses here are spills, not values.
   - Separately, the control's own virtual plans are below v18 on 0357 and 0494 but do not fit 48 registers. A
     better allocator for non-exact plans (the Belady fallback thrashes) is a separate lever worth its own unit.

## Recommendation
**Continue (opt-in), not promote.**
- **Keep:** the exact window selector (alt-exact, K=8, w=3) as an optional split_beam constructor mode.
- **Drop:** the greedy-on-alternatives arm.
- **Next step:** fresh-ID confirmation with the pool-96 retry on both sides at matched CPU. Then try an
  allocation-aware tie-break.

The decision should not use v18 as the reference. Against the matched control the effect is small (about 0.6–0.8%)
and depends on allocation luck on about a quarter of the IDs.
