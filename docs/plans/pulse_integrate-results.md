# U6 integration results: U1 families × U2 selectors on U4 cuts (pulse_integrate)

This is the plan's only U1×U2 conditional integration (`2026-12-17-feat-parallel-pulse-research-plan.md`, section U6). Everything is opt-in. U1, U2 and U4 are called as libraries and are not modified. No default path, production setting, submission or full-dataset run is involved.

**Decision: stop the integration.** No physical gain.

- 0 of 193 gain-eligible cuts produced a union below baseline, in any family × selector combination.
- The first failing stage is **generation coverage**, not selection and not allocation.
- On none of the 193 cuts could U1's generator find an alternative for all 4 obligations, at a cost comparable to the oracle.
- Even with complete ≤ 2-helper families (32–58 CPU-s per cut), 5 of the 6 sampled cuts still had an obligation with no alternative.
- No correctness discrepancy: 0 of 376 negative controls produced a union below baseline.

## 1. Branch, commits, reproduction

- Branch `pulse/u6-integration`. It is based on a55465e (solver baseline 93a4bc5) with U1–U5 merged.
- Commits: `bb6b98f` (module, driver, tests), plus the results commit that adds this file (see `git log`).
- Manifest: `/home/user/wt/manifest.json`.
  - dev30, seed 0, 4 vCPU and 15 GB, shared. Python 3.13.18.
  - Hashes: puzzles `b0c70d84…`, v18 `9df5e8b6bf6fa03e4180f39024b7cff5b03306ffc19f8d83a31ec3324720a799` (rechecked by `validate`), dev30 `9807ee7a…`.
- Inputs: `/home/user/wt/exchange/u4_cuts_v1.jsonl` and the sidecar `u4_cuts_meta.jsonl`.
  - Fixture sha `5f74fa1d60484febc75dc5aeb6f4fd876b8c72b8d1f5c3ee36bef8850a05bc43`.
  - Sidecar sha `fcc481162d087f6be549c72cc51047274dfa24db0c98f200694a396a49212bd4`. Both match U4's report.
  - Cuts exist for 36 of the 37 dev30 IDs. scored_0061 has none.

```bash
taskset -c 0-2 python3 -m unittest tests.test_pulse_integrate              # 9 tests (full suite: 150 OK)
taskset -c 0-2 env PYTHONPATH=src python3 scripts/pulse_integrate.py validate
# timed arms + matched control (bench lock, isolated core), one locked command per status
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_integrate.py run \
  --status unknown --hmax 2 --node-cap 128 --K 16 --out submissions/pulse_integrate/main_unknown.jsonl
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python3 scripts/pulse_integrate.py run \
  --status infeasible --hmax 2 --node-cap 128 --K 16 --out submissions/pulse_integrate/main_infeasible.jsonl
# untimed coverage ceiling: complete <= 2-helper families on 6 unknown cuts (smallest pool per ID)
taskset -c 0-2 env PYTHONPATH=src python3 scripts/pulse_integrate.py run --status unknown --hmax 2 \
  --node-cap 1000000 --K 16 --no-control --cut-ids scored_0947/u4c00012 scored_0968/u4c00013 \
  scored_0618/u4c00014 scored_0864/u4c00012 scored_0517/u4c00007 scored_0174/u4c00011 \
  --out submissions/pulse_integrate/ceiling_h2_full.jsonl
# hmax 2/3/4 cost wall (one process per call, for ru_maxrss)
flock /home/user/wt/bench.lock taskset -c 3 bash -c 'for cut in scored_0947/u4c00012 scored_0517/u4c00007; do for h in 2 3 4; do for c in 5 20 100; do
  env PYTHONPATH=src python3 scripts/pulse_integrate.py wall --cut $cut --hmax $h \
    --node-cap $c --out submissions/pulse_integrate/wall.jsonl; done; done; done'
PYTHONPATH=src python3 scripts/pulse_integrate.py summarize submissions/pulse_integrate/main_unknown.jsonl \
  submissions/pulse_integrate/main_infeasible.jsonl
```

## 2. Configuration

Each cut goes through these stages, and every stage is recorded in its row.

| Stage | What it does |
|---|---|
| Validate | Both independent loaders run: U2 `load_fixture` and U4 `validate_record`. Each replays every baseline plan. Sidecar consistency is checked: \|N\| = baseline_writes, k = \|N\| − 1 − \|D\|, the plans write exactly N, D ⊆ N. The cut is then rebuilt from verified v18 (`DagState`, `Cut`, `describe`), and S, D, k, the incumbent length and the baseline plans must equal the record. Result: 569/569 rebuilt, 0 rejected. |
| Generate | U1 `gen_plans(S, goal, limit, hmax=2, node_cap=128)` runs once per obligation, with witnesses from `witness_for_set`. Identical generation feeds both families. |
| Retain | Per goal, K = 16 under `shortest` (shortest-first) and under `helper_div` (helper-first with distinct intermediates), using U1 `retain` with T = D. Each family is scored twice: generated plans only, and generated plans plus the cut's own baseline plan outside K (`+b`). |
| Select | U2 `build_options` (incidental prefixes on), then `greedy_select` (fixed goal order) and `exact_select` (node cap 200k, never reached), on identical options. Every union witness is replayed by `replay_union`. |
| Physical | Only for a union of ≤ \|N\| − 1 writes: U4 `splice` (acyclic check), `virtual_registers.squeeze` (48 registers), `check_program` on the whole puzzle, strictly shorter than v18. |
| Control | U4's original repair on the same cut: `pulse_overlap.try_cut`, the exact relaxed helper oracle followed by the same splice, squeeze and verify path. Its deadline equals that cut's end-to-end arm CPU. |
| CPU | Process time per cut, covering validation, generation, both retentions, all 8 selections and physical replay. Generation is charged to every combination. Wall time is reported separately. |

**Why hmax = 2.** The task asked for 3–4 helpers with a node cap, and that was measured (`wall.jsonl`).

- `gen_plans` records plans only at visited nodes. Layer 1 has |F(S)| nodes: 8,062–78,905 over the 193 unknown cuts, median 26,044. Below |layer 1| + 1 nodes, hmax 3 or 4 therefore returns exactly the plans of hmax 2.
- It also costs about 20× the CPU, because it builds the layer-2 frontier:

Measured under the bench lock on core 3, one process per call:

| Cut / goal (\|S\|) | Cap | hmax 2 CPU s / RSS MB | hmax 3 | hmax 4 | Plans |
|---|---|---|---|---|---|
| 0947/u4c00012 / 114789808 (80) | 100 | 0.10 / 31 | 2.56 / 328 | 2.94 / 328 | 0 for all |
| 0517/u4c00007 / 481806864 (89) | 100 | 0.14 / 34 | 3.28 / 408 | 3.23 / 408 | 0 for all |

- Reaching the first hmax-3 node needs all of layer 1: 8–79k nodes at about 3 MB of frontier each. By extrapolation, that is at least 25 GB on a 15 GB machine. This was not run.
- A complete layer 1 at hmax 2 costs 32–58 CPU-s per 4-goal cut on the smallest pools (\|S\| 80–90). On scored_0968/u4c00010 (\|S\| 168) it costs 109 CPU-s for a single goal. These are indicative development timings on taskset 0-2, not run under the lock.
- So the timed arm uses hmax 2 with a deterministic cap of 128 nodes per goal. The coverage ceiling is measured separately, untimed.

## 3. Results

### Gain-eligible cuts: the 193 cuts with oracle status unknown (all k = 2, \|D\| = 4, \|N\| = 7)

On every one of these cuts the oracle had already excluded ≤ 1 helper (`oracle_exhausted` = 1). So the only possible strict gain is a union of exactly 6 writes: the 4 obligations plus 2 helpers.

**Funnel.** The same counts hold for both families × both selectors.

| Stage | shortest / greedy | shortest / exact | helper_div / greedy | helper_div / exact |
|---|---|---|---|---|
| Cuts | 193 | 193 | 193 | 193 |
| Cuts with alternatives for every obligation | 0 | 0 | 0 | 0 |
| Union selected, generated only | 0 (193 `infeasible_restricted`) | 0 | 0 | 0 |
| Union selected, with baseline (`+b`) | 193 | 193 | 193 | 193 |
| `+b` union below baseline | 0 | 0 | 0 | 0 |
| Acyclic splices | 0 | 0 | 0 | 0 |
| Allocation OK | 0 | 0 | 0 | 0 |
| Verified shorter | 0 | 0 | 0 | 0 |

- `+b` union cost: exact = 1,351 = baseline on 193/193, for both families.
- `+b` greedy: 1,402 for shortest-first, with 154/193 at baseline; 1,383 for helper_div, with 172/193 at baseline.
- Matched-CPU control (U4 repair): 193 unknown, 0 verified shorter.

**Where coverage is lost.** Goals with at least one generated plan, by the helper count of the cut's own baseline plan for that goal. Other obligations count as helpers, as they do in U1.

| Baseline helpers | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| Unknown cuts: goals / with plans | 195 / 195 | 166 / 166 | 150 / 60 | 125 / 4 | 81 / 3 | 27 / 0 | 28 / 0 |
| All 569 cuts: goals / with plans | 519 / 519 | 595 / 595 | 423 / 224 | 396 / 55 | 194 / 17 | 105 / 4 | 44 / 0 |

- Each unknown cut has 3 goals with plans on 83 cuts, 2 on 74, 1 on 31 and 0 on 5.
- Every goal whose baseline plan uses ≤ 1 helper is covered. Every missing goal is a deeper one, typically at the end of a chain whose baseline derivation passes through the other obligations.
- At cap 128, only ≤ 1-helper plans are complete. In the complete ≤ 2-helper ceiling below, 6 of the 7 goals whose baseline plan uses ≥ 3 helpers still have no plan (5 of 6 at 3 helpers, 1 of 1 at 5), so they need ≥ 3 values outside S.

**Coverage ceiling** (untimed diagnostic on taskset 0-2, not under the lock, so its CPU is indicative; 6 unknown cuts, the smallest pool per ID, complete ≤ 2-helper families with `status = complete` on all 24 goals):

- Only 1 of 6 cuts (scored_0517/u4c00007) has plans for every goal.
- Its best union is 7, which equals the baseline. Here the capped family beats shortest-first: generated-only exact gives 7 with helper_div against 8 with shortest-first, because goal 4405 has 1,302 complete plans, so K = 16 matters.
- The other 5 cuts each have at least one goal with zero plans that need ≤ 2 helpers (scored_0174 has two).
- Best union minus baseline: 0 on 6/6. Generation cost 32–58 CPU-s per cut, 274.8 s in total.

### Negative controls: the 376 cuts with oracle status infeasible (287 with k = 1, 89 with k = 2)

- Unions at or below \|N\| − 1: **0**, across all 8 family × selector × baseline combinations. Discrepancies: 0.
- 39 cuts have alternatives for every goal.
  - On these, generated-only exact gives 24 at baseline and 15 above.
  - Shortest-first and helper_div tie on 38 of the 39, and helper_div is better on 1.
- Matched-CPU control: 328 proved infeasible again, 48 unknown (their matched deadline was only the arm's 0.23–0.85 s), 0 shorter.

### CPU (process time, core 3 under the bench lock; wall time within 1 % of CPU)

| | 193 unknown | 376 infeasible | All 569 |
|---|---|---|---|
| Arm, end to end | 433.1 s (median 1.82 s per cut, max 7.16 s on scored_0992/u4c00014, \|S\| 254) | 436.7 s (median 0.62 s, max 9.98 s) | 869.8 s |
| of which generation | 432.8 s | 435.9 s | 868.7 s (99.9 %) |
| of which retention + 8 selections | about 0.2 s | about 0.3 s | about 0.5 s |
| Validation and rebuild | 0.05 s | 0.08 s | 0.13 s |
| Control (matched deadline) | 433.4 s | 35.4 s | 468.8 s |

- Per ID, over the 36 IDs with cuts, the arm costs a median of 17.4 CPU-s and a maximum of 77.0 s (scored_0992, 16 cuts).
- The 193 gain-eligible cuts span 30 IDs, at a median of 10.1 CPU-s per ID and a maximum of 41.4 s.
- The arm ran with no per-ID cap. Against the plan's 2 CPU-s per ID budget, 32 of the 36 IDs would overrun, and generation alone accounts for the excess.
- Peak RSS was 120 MB.

### Worst counterexample

- **Quality:** none. No union was below baseline anywhere.
- **Selection:** scored_0856/u4c00014, scored_0856/u4c00011 and scored_0357/u4c00011, with the baseline plans included.
  - Fixed-order greedy selects 10 writes against a 7-write baseline, because it takes locally cheaper generated plans that do not share.
  - Exact selects 7, the baseline.
  - Greedy is worse than exact on 263 family-cut pairs across all cuts, and never better. A greedy-selected splice would have been longer than the incumbent.
- **Coverage:** scored_0947/u4c00012, goal 114789808.
  - Zero plans with ≤ 2 helpers after a complete layer-1 search: 8,062 nodes, part of 32 CPU-s for the cut.
  - At hmax 3, 100 nodes cost 2.85 s and 328 MB and still found nothing.

## 4. Correctness validation

- **Replay validation.**
  - All 569 records pass both independent loaders, which replay every plan.
  - All 569 are rebuilt exactly from verified v18: S, D, k, |N|, the incumbent length and the baseline plans.
  - The 376 infeasible and 193 unknown cuts have `oracle_exhausted` 1/2 and 1 respectively, as the discrepancy rule assumes.
- **Discrepancy rule.**
  - Any union of ≤ \|N\| − 1 writes on a cut the oracle proved infeasible blocks the arm.
  - So does any union of ≤ \|D\| + `oracle_exhausted` writes on an unknown cut.
  - Neither fired: 0 of 569.
- **Tests** (`tests/test_pulse_integrate.py`, 9, OK; independent reference `tests/pulse_reference.relaxed_writes`):
  - Valid tiny records rebuild.
  - Six tampered inputs are rejected: bad arithmetic, S∩D, wrong k, wrong N, a goal without a plan, missing meta.
  - A wrong pool is rejected by the rebuild.
  - **Hand-made positive case:** U4's wasteful tiny program, cut {5,10,12,13} with D = {12,13}, S = {1,2,3} and a baseline of 4. The generated union 6, 12, 13 has 3 writes. It is spliced, squeezed, verified with `check_program`, and the program is strictly shorter. Every union is ≥ the brute-force optimum, and the control repair is also shorter.
  - **Negative controls:** on an optimal tiny program, every cut is brute-force infeasible. No union falls below baseline and the control proves infeasible.
  - The discrepancy check is live: deliberately mislabelled feasible cuts are flagged.
  - Greedy and exact see identical plan lists, exact is never worse, and `+b` exact never exceeds the baseline.
  - hmax 3 returns the same plans as hmax 2 at a small cap.
- The full repository suite passes: 150 tests.

## 5. Result categories

1. **Verified solution quality: no gain.**
   - 0 programs spliced. Marginal savings over v18 are 0 for every arm.
   - The control also finds 0 shorter programs.
   - There is nothing for paired W/T/L to separate: all 569 cuts tie v18.
2. **Exact proof capability: none added.**
   - Capped and complete ≤ 2-helper families certify nothing about the cut. The exact selector certifies only the supplied lists.
   - All 193 unknown cuts stay unknown.
   - At matched CPU the control re-proves 328 of the 376 infeasible cuts, and the integration arm proves none.
3. **Computational efficiency: negative.**
   - Selection is negligible: about 0.5 s of U2 time over 569 cuts × 8 runs.
   - Generation takes 99.9 % of the arm's 870 CPU-s, and it scales with |F(S)|, which is 8k–79k on the unknown cuts.
   - The plan's 2 s per ID budget cannot cover it.
4. **Negative results and likely explanations.**
   - **(a) Generation coverage.** U1 plans must be self-contained from S, so each obligation is derived from scratch, and the other obligations count as helpers. The deepest obligation of a 4-goal chain needs 3–6 such values, but an affordable generator reaches ≤ 1 complete (cap 128) or ≤ 2 complete (32–58 s).
   - **(b) hmax 3–4 is out of reach.** It is not slow but infeasible here: the first layer-2 node needs the complete layer-1 frontier, about 3 MB per node.
   - **(c) No cheaper alternative surfaced, but the evidence is thin.**
     - The 39 fully covered negative controls cannot show slack, because the oracle proved them infeasible.
     - The only fully covered gain-eligible cut is the single untimed ceiling cut (scored_0517/u4c00007), where the union equals the baseline.
     - The other 192 unknown cuts remain unknown: this run neither finds nor excludes a 6-write union there.
     - This is consistent with U1's finding that v18 already holds the best local plan, but it does not prove it.
   - **(d) Greedy is unsafe on mixed lists.** Exact selection matters for safety but not for gain: greedy lost up to 3 writes against exact, and exact only ever recovered the baseline.
   - **(e) Physical scheduling was never reached.** So this run says nothing about allocation losses. U4's sample positive control showed the splice path itself works.

## 6. Recommendation and next step

**Stop the U1×U2 integration and defer both units as a repair method on v18.** The stop rule is met: no physical gain. The failing stage is generation coverage, shown above.

What would have to change before revisiting:

1. A generator that treats the other obligations as free when deriving a goal: either S ∪ (D∖{g}) with a dependency-order check at union time, or U4's free-closure semantics. That changes the fixture contract (plans no longer self-contained from S), so it needs a contract revision first. Within today's contract, the deepest obligation is unreachable.
2. Even then, the helper budget of 2 for these cuts is exactly what U4's oracle searches, and it did not finish within 1 s per cut. A family-based search would only be worth it if it beats that oracle on proofs per CPU-second, and nothing here suggests it does.
3. Keep `exact_select` over greedy for any future list-based splice. Greedy on lists that mix generated and baseline plans can produce unions longer than the incumbent.

## 7. Data (sha256)

Raw rows are in `submissions/pulse_integrate/` (gitignored). Copies are in `docs/plans/pulse_integrate-data/`, each file under 1 MB, with checksums in `SHA256SUMS`.

| File | sha256 |
|---|---|
| `main_unknown.jsonl` (193 rows) | `b0c2dcd730f1270ad2b3a2fde69904711b67bfc54ac86516360c33007e0750fb` |
| `main_infeasible.jsonl` (376 rows) | `811e7c70976068008752b7315f47548c5a0b99ae79e558a18d62e169e16f7a06` |
| `ceiling_h2_full.jsonl` (6 rows, untimed) | `e044d1aab73b1cbc56208007b597ba6b1fdedfab6f5209a58db190b18b710c73` |
| `wall.jsonl` (18 rows, bench lock, core 3) | `4d3a7bcd2f7b654f017041777fa573d0c5c29b05cefa3dcb4599e04649a3bac6` |
| `main_all.summary.json` | `e1c9ccead90582db195a5fa5d2cf3055fb274fe83069ab17087ca805cd4c80f3` |

The timed rows are deterministic except for the CPU columns and the control's deadline-dependent status.
