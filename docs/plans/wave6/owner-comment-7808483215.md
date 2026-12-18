[Claude] **U4 — Overlapping repairs on large incumbents (pulse_overlap)** — worker report (parallel research plan `a55465e`)

Branch [`pulse/u4-overlap`](https://github.com/mabolivar/kaggle-santa-2026/tree/pulse/u4-overlap) @ [`9f41958`](https://github.com/mabolivar/kaggle-santa-2026/commit/9f419580dfed8844e404d3c392949c5c16271067) · [results doc](https://github.com/mabolivar/kaggle-santa-2026/blob/9f419580dfed8844e404d3c392949c5c16271067/docs/plans/pulse_overlap-results.md) · code [`src/santa/pulse_overlap.py`](https://github.com/mabolivar/kaggle-santa-2026/blob/9f419580dfed8844e404d3c392949c5c16271067/src/santa/pulse_overlap.py), [`scripts/pulse_overlap.py`](https://github.com/mabolivar/kaggle-santa-2026/blob/9f419580dfed8844e404d3c392949c5c16271067/scripts/pulse_overlap.py), [`tests/test_pulse_overlap.py`](https://github.com/mabolivar/kaggle-santa-2026/blob/9f419580dfed8844e404d3c392949c5c16271067/tests/test_pulse_overlap.py)

**Coordinator summary.** **Defer as a score method; keep the cut generator/validator as proof and fixture tooling.** 0/37/0 vs v18 in every arm at 2 CPU-s. Diagnostic: 23,595 shared-boundary cuts proved locally infeasible at k ≤ 2, 1,174 unknown, 0 feasible, so this is proved local tightness, not merely failing to beat v18. Pipeline verified on the unpolished sample submission (−10,555 instructions). Gains, if any, need k ≥ 3 (57,362 cuts excluded). Exported 569 safe cuts (193 unknown) for U6.

<details><summary>Full worker report (verbatim results doc)</summary>

# U4 (parallel plan) — overlapping repairs on large incumbents: results

Unit U4 of `2026-12-17-feat-parallel-pulse-research-plan.md`. This is separate from the
M12 shared-helper screen. Everything is opt-in, and no default path or core file is changed.

**Decision: defer.** On v18 the shared-boundary neighbourhoods expose no improvable shared work
at k ≤ 2:

- In the timed arms, 0 of 16,135 oracle decisions were feasible.
- In the untimed diagnostic, 0 of 24,769 were feasible. Of the 18,219 cuts examined outside the
  control's family, 17,845 were proved locally infeasible and 374 were unknown.
- At 2 CPU-seconds per arm per ID, every arm ties v18 on all 37 IDs.

The repair pipeline works. On the unpolished sample submission, the overlap arm saves 10,555
instructions with all 37 programs verified and no overruns. The safe cuts are exported as
fixture v1 for the U1×U2 integration.

## 1. Branch, commits, reproduction

- Branch `pulse/u4-overlap`, base `a55465e` (solver baseline `93a4bc5`).
- Bench lock: the v18 screen held it for about 7 minutes. The sample positive-control screen
  held it for about 22 minutes, over the 20-minute guideline, because the control arms overran
  by up to 15×.
- Commits: `5feb9d7` (module, driver and export), `311af84` (tests), and the results commit that
  adds this file (see `git log`).
- Manifest: `/home/user/wt/manifest.json`, recorded below.
  - dev30, all 37 IDs, seed 0.
  - puzzles sha256 `b0c70d84…`, v18 sha256 `9df5e8b6…`.
  - Hardware: 4 vCPU and 15 GB, shared.
- Python 3.13.18. No new dependencies.

```bash
# tests (17; includes the brute-force reference and the control-sampler check)
taskset -c 0-2 env PYTHONPATH=src python -m unittest tests/test_pulse_overlap.py
# fixture v1 export (+ 1 s oracle status per cut in the sidecar)
taskset -c 0-2 env PYTHONPATH=src python scripts/pulse_overlap.py export --oracle-seconds 1.0
# timed equal-CPU screen on v18 (bench lock, isolated core)
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python scripts/pulse_overlap.py screen \
  --arms control_k1 control_k2 overlap_k1 overlap_k2 --seconds 2 --seed 0 \
  --out submissions/pulse_overlap/screen_v18.jsonl
# positive control (unpolished sample submission)
flock /home/user/wt/bench.lock taskset -c 3 env PYTHONPATH=src python scripts/pulse_overlap.py screen \
  --base data/sample_submission.csv --arms control_k1 control_k2 overlap_k2 --seconds 2 --seed 0 \
  --out submissions/pulse_overlap/screen_sample.jsonl
# untimed diagnostic funnel (no score claim)
taskset -c 0-2 env PYTHONPATH=src python scripts/pulse_overlap.py diag --kmax 2 --k2-seconds 0.5 \
  --max-nodes 200000 --id-seconds 30 --out submissions/pulse_overlap/diag_v18.jsonl
# tables
PYTHONPATH=src python scripts/pulse_overlap.py summarize --out submissions/pulse_overlap/screen_v18.jsonl
```

## 2. Configuration and raw data

### Method

| Step | What it does |
|---|---|
| Lift | `path_relinking.lift`, through `pulse_dag.DagState`; dead writes are dropped. On every dev30 v18 program, the needed definitions equal the program length, and a no-op `squeeze` returns v18's exact length with an exact fit. So v18 has no rebuild or scheduling slack. |
| Cuts | Anchors are shared helpers (≥ 2 users) and targets that have users. Roots are 2–4 targets below the anchor, or the anchor's direct users. All groups are taken when there are ≤ 10 candidates; otherwise consecutive windows plus pairs among the first 10. |
| Core | `{anchor} ∪ roots ∪ (desc(anchor) ∩ anc(roots))`, built both with and without the anchor. It is extended by private non-target operand cones (the control's rule), then made convex. The cap is 12 nodes, the same as the control. |
| Obligations and pool | D is the removed targets plus removed values with an outside user. S is the starts plus the kept non-descendants of N. k = \|N\| − 1 − \|D\|. Negative k is skipped. k ≤ kmax (1 or 2) is eligible, and larger k is excluded and tracked. |
| Validation | Every S value is re-executed from the starts by its kept definition, in source order. A definition that reads N rejects the cut. D ∩ S must be empty. The baseline plan of every goal must be self-contained from S and replay. 0 invalid cuts among the 24,769 examined in the committed diagnostic. A development pass that described all 111,431 distinct v18 cuts (not committed) also found 0. |
| Oracle | `helper_pulse.decide(Query(S, D, D, limit), k)`, the exact relaxed helper search. k ≤ 1 shares the arm's budget; k = 2 is capped at 0.5 s per decision, as in the control. |
| Splice and verify | The witness is replayed independently. N is replaced, and the cycle check uses `closure`. Then `virtual_registers.squeeze` (with `info` to separate exact fit from Belady), then `check_program` on the whole puzzle. The cut is accepted only if the program is strictly shorter; otherwise the incumbent is kept. |
| Order | k, then \|N\|, then values. The arm restarts after each acceptance. |

### Arms and budget

Each arm runs separately per ID, from v18, seed 0, with 2 CPU-seconds. The budget includes
lifting, generation, oracle, squeeze and verification.

| Arm | Definition |
|---|---|
| `control_k1` | `pulse_dag.improve(kmax=1)`, the existing default setting of the dag arm |
| `control_k2` | `pulse_dag.improve(kmax=2)` |
| `overlap_k1` | Shared-boundary cuts, k ≤ 1 |
| `overlap_k2` | Shared-boundary cuts, k ≤ 2 |

CPU (process time) and wall time are measured around each arm. An overrun is CPU above 2.1 s.

### "Differs from control"

A cut is in the control's family if `DagState.neighbourhood(seeds, 12) == N` for some seed set
of ≤ 3 nodes. The control samples 1–3 seeds. Every node that is a target, has an outside user,
or is not an operand of N must be a seed.

This rule was checked against the real sampler. Every neighbourhood that `pulse_dag.improve`
passed to `try_neighbourhood` was recorded and classified:

- **v18:** 3,020 neighbourhoods over 6 dev30 IDs (0021, 0968, 0947, 0461, 0255, 0930), 1 s
  each, seed 0. 1 of them hit the 12-node cap.
- **Random tiny programs:** caps 4 and 12, in a test.

All were classified as control-shaped, with no false "differs".

### Files

Raw rows are in `submissions/pulse_overlap/` (gitignored). Copies are in
`docs/plans/pulse_overlap-data/`.

| File | sha256 |
|---|---|
| `screen_v18.jsonl` | `d6c721611bafc96d34b86af7500a03d326772628ee8ece932c1eddb94303fed7` |
| `screen_sample.jsonl` (2.1 MB, not committed) | `b289babde4125ff9f42456f5201d7ebf9b8ab0bc92c62956301896b7b96b4170` |
| `screen_sample_noprog.jsonl` (committed copy without programs) | `b6e5d82e7dbe89d5e52bcaba1abf0ec374fd5f48d5663a532d772341cadf33b5` |
| `diag_v18.jsonl` | `3554bae3721b40cc66a35baac0dbc38f662aa8f51bffe6556321010cd41008fd` |
| `u4_cuts_v1.jsonl` (exchange) | `5f74fa1d60484febc75dc5aeb6f4fd876b8c72b8d1f5c3ee36bef8850a05bc43` |
| `u4_cuts_meta.jsonl` (exchange, with oracle status) | `fcc481162d087f6be549c72cc51047274dfa24db0c98f200694a396a49212bd4` |

The fixture hash is deterministic. The sidecar hash is not reproducible bit for bit: its oracle
statuses come from a 1 s wall-clock cap per cut, so a borderline k = 2 cut can flip between
unknown and infeasible.

In the timed arms' raw rows, `differs_from_control` is always 0 because those arms do not
compute it (they flag only feasible cuts, and there were none). The diagnostic computes it for
every examined cut.

The manifest hashes in full: puzzles
`b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`, v18
`9df5e8b6bf6fa03e4180f39024b7cff5b03306ffc19f8d83a31ec3324720a799`, dev30
`9807ee7ae60c90efa8b09f7dc08a516d0cfb481dda4cc0146a3fbfd03e62a21b`.

## 3. Results

### Timed screen on v18 (dev30, 37 IDs, 2 CPU-s per arm per ID, bench lock, core 3)

| Arm | Valid | Invalid or missing | Raw length | Saved vs v18 | IDs improved | CPU s (sum) | CPU max | Wall s (sum) | Overruns > 5% |
|---|---|---|---|---|---|---|---|---|---|
| v18 | 37 | 0 | 5957 | – | – | – | – | – | – |
| control_k1 | 37 | 0 | 5957 | 0 | 0 | 45.7 | 2.02 | 46.0 | 0 |
| control_k2 | 37 | 0 | 5957 | 0 | 0 | 66.3 | 2.53 | 66.8 | 6 (0912, 0856, 0446, 0992, 0494, 0424) |
| overlap_k1 | 37 | 0 | 5957 | 0 | 0 | 64.4 | 2.10 | 64.7 | 0 |
| overlap_k2 | 37 | 0 | 5957 | 0 | 0 | 71.6 | 2.18 | 72.2 | 3 (0992, 0255, 0494) |

- Paired W/T/L between every pair of arms, on 37 common valid IDs: 0/37/0.
- Marginal savings over v18: 0 for every arm.
- control_k1 stops early on small IDs, after 4,000 stale samples, so it uses less CPU.

### Funnel at equal CPU (sums over 37 IDs)

| Stage | overlap_k1 | overlap_k2 | control_k1 | control_k2 |
|---|---|---|---|---|
| Cuts generated / distinct | 452,720 / 111,431 | same | sampled | sampled |
| Over the cap | 254,292 | same | – | – |
| Invalid (S not executable, leak, …) | 0 | 0 | – | – |
| k < 0 skipped | 20,061 | 20,061 | – | – |
| k > kmax excluded | 68,682 | 57,362 | 3,784 | 159 |
| Oracle decisions | 15,884 | 16,135 | 13,786 tried | 1,397 tried |
| Proved infeasible (local) | 15,882 | 16,127 | 9,991 | 1,116 |
| Unknown | 2 | 8 | 0 | 121 |
| Feasible, virtual gains, allocation losses, verified savings | 0 | 0 | 0 | 0 |

The overlap arm's queue is ordered by k, so nearly all of its 2 s budget went to k ≤ 1
decisions. overlap_k2 made only 251 more decisions than overlap_k1. The arm decides more cuts than the control per CPU-second. It does so because it
indexes cuts once and decides k ≤ 1 cheaply, not because it finds anything.

### Untimed diagnostic funnel on v18

This run is diagnostic only. It used at most 30 CPU-s per ID, 0.5 s and 200k nodes per k = 2
decision, and taskset 0-2.

| Stage | Count |
|---|---|
| Eligible cuts (0 ≤ k ≤ 2) | 34,008: 12,381 with k = 0, 10,307 with k = 1, 11,320 with k = 2 |
| Examined | 24,769. The 30 s cap hit 32 of 37 IDs; 96 k = 1 and about 9,100 k = 2 cuts were not reached. |
| Outside the control family (needs > 3 seeds) | 18,219 examined |
| Proved infeasible | 23,595: 12,381 with k = 0, 10,211 with k = 1, 1,003 with k = 2. Of these, 17,845 are outside the control family. |
| Unknown | 1,174, all k = 2 |
| Feasible | 0 |

The same 0 holds for virtual gains, allocation failures, Belady fallbacks, replay failures,
missed strict gains, and verified savings.

**No virtual win ever appeared on v18, so no scheduling failure exists to identify.** The first
stage that blocks is the oracle itself. Every completed decision is a clean local exclusion.

### Positive control (sample submission, same arms and budget, bench lock)

| Arm | Raw length (sample 58,479) | Saved | IDs improved | CPU s (sum) | CPU max | Overruns |
|---|---|---|---|---|---|---|
| control_k1 | 50,785 | 7,694 | 29 | 391.2 | 29.8 | 32 of 37 |
| control_k2 | 50,417 | 8,062 | 30 | 377.0 | 30.9 | 32 of 37 |
| overlap_k2 | 47,924 | 10,555 | 36 | 68.3 | 2.07 | 0 |

- **Verification and splice path.** All 111 programs passed `check_program`. The overlap arm had
  1,002 feasible decisions, and every one gave a virtual gain (1,047 writes). There were 0 cyclic
  splices, 0 allocation failures, 0 Belady fallbacks and 0 replay failures, and all 1,002 were
  accepted.
- **Where the savings come from.** Physical savings (10,555) far exceed virtual savings because
  `squeeze` also drops the sample's dead writes and rebuilds. Only 8 of the 1,002 accepted cuts
  were outside the control's family. So this control demonstrates the pipeline, not a
  shared-boundary advantage.
- **Control overruns (measured).** The control builds `DagState.index` (`enumerate_recipes`
  over every held value) on every restart, and nothing interrupts it. On the sample it costs
  8.9 s (scored_0968, 1,422 values) and 17.3 s (scored_0751, 1,963 values). `squeeze` of the
  same DAGs costs 0.01 s. That is why the control arms run up to 30 s on a 2 s budget. The
  overlap arm does not build that index.

### Worst counterexample

There are no losses or invalid rows. The hardest region is k = 2 on the mid-size IDs:

- scored_0517: 54 unknown k = 2 decisions, with 0 proved, inside the 30 s diagnostic.
- scored_0127 and scored_0275 are similar.

These remain "unknown". They do not certify a miss.

## 4. Correctness validation

The test file is `tests/test_pulse_overlap.py`: 17 tests, OK.

- **Independent reference.** `tests/pulse_reference.relaxed_writes` does a BFS over value sets
  with independently derived arithmetic. It was compared with the repair decision (feasible
  means min writes ≤ \|N\| − 1) on 134 cuts with 0 ≤ k ≤ 2 from 25 random tiny programs (limit
  30): 92 feasible and 42 infeasible. There were 0 discrepancies.
- **Edge cases.** Each has its own test:
  - An external consumer keeps a removed shared helper in D.
  - A descendant of N is never in S.
  - A descendant leak is rejected as `plan_not_self_contained` and fixed by `convex`.
  - A target used as a helper stays in D.
  - Bitmask k and D match the set computation.
  - Under simulated allocation failure the incumbent is kept and `alloc_fail` is counted.
  - With a 3-register file the output is valid and never longer.
  - The no-op on an optimal program returns it unchanged.
  - Under a forced timeout (0 nodes), every expanding search is unknown, the incumbent is kept,
    and any infeasible answer is a zero-expansion decision that agrees with brute force.
  - A positive repair is verified shorter.
- **Fixture.** The plan's embedded `share-7` example validates. The conversion round trip
  `[result, op, left, right]` ↔ `Recipe(op, left, right, result)` is tested. The validator
  rejects D ∩ S, a plan not ending in its goal, duplicate writes, unsorted arrays and inexact
  division.
- **Export.** Every exported record was re-validated (keys, sorting, ranges, D ∩ S = ∅,
  D ⊆ T, and every plan replayed) before writing.
- No discrepancy was found.

## 5. Results by category

1. **Verified solution quality.** There is no gain: 0 instructions saved on dev30 v18 by any arm,
   and 0/37/0 paired against the private-cone control at equal CPU.
2. **Exact proof capability.** These proofs are local only and are not whole-puzzle bounds.
   - 23,595 shared-boundary cuts are certified not improvable from their pool at their k.
   - 17,845 of them lie outside the private-cone control's sampled family.
   - Together with Milestones 2–3, this extends "v18 is locally optimal" from contiguous windows
     and private cones to shared-boundary cuts of up to 12 nodes at k ≤ 2.
   - Some k = 2 cuts are still unknown. The timed screen left 8 unknown, and the 0.5 s/200k-node
     diagnostic left 1,174. About 9,100 k = 2 cuts were not reached in the diagnostic.
3. **Computational efficiency.** At the same CPU, overlap_k1 decides 15,884 cuts against the
   control's 9,991 completed proofs, but CPU was not equal (64.4 s against 45.7 s, because the
   control stops early on small IDs). Per CPU-second that is about 247 decisions against about
   219 proofs, which is comparable throughput. On large incumbents the overlap arm respects the
   CPU budget (0 overruns on the sample, max 2.18 s on v18). The control overruns by up to 15×,
   because its uninterruptible pool-wide recipe index takes 9–17 s per build. This is a budget
   and accounting observation, not a quality result on v18.
4. **Negative results and likely explanations.**
   - **v18 has no virtual slack to remove.** Needed definitions equal program length, and the
     no-op squeeze reproduces v18 exactly, so a gain must come from a cheaper derivation.
   - **Removing a shared helper does not create cheap slack.** It adds one node and one
     obligation, so k is unchanged, and the private cones it unlocks gave no cheaper
     re-derivation at k ≤ 2.
   - **The useful region may be at k ≥ 3, which this unit excluded.** Of the distinct cuts,
     57,362 have 3 ≤ k ≤ 9. At k = 2 the oracle already costs 0.5 s or more per decision on a
     roughly 200-value pool.
   - **Coverage is incomplete.** 254,292 of the 452,720 generated groups exceeded the 12-node
     cap and were never tested. The diagnostic also left about 9,100 k = 2 cuts unexamined. The
     claim therefore covers cuts of at most 12 nodes in the examined part of the queue.
   - **Construction already exploits shared helpers.** Milestone 4 found that the constructor
     (`split_beam` with look-ahead and LNS) already uses shared structure.

## 6. Recommendation

**Defer U4 as a score method on v18.** There is no verified gain over the private-cone control.
Stop rules met: "Defer if no verified gain over private cones", and there are no virtual wins to
diagnose.

**Keep:**

- The exported safe cuts for the coordinator's U1×U2 integration.
- The cut generator and validator as proof and fixture tooling.

**The 569 exported cuts** (`/home/user/wt/exchange/u4_cuts_v1.jsonl`):

- Deterministic: up to 8 per k ∈ {1, 2} per ID, \|D\| between 2 and 4, all outside the
  control's family.
- In the sidecar's 1 s oracle run, 287 k = 1 cuts were infeasible, 89 k = 2 were infeasible and
  193 k = 2 were unknown.
- So any U1/U2 gain must come from the 193 unknown k = 2 cuts.
- The 376 infeasible cuts can serve as negative controls only. The relaxed oracle is exact for
  the stated pool and budget, so a selector reporting a union of ≤ \|N\| − 1 writes on them
  would be a correctness bug.

**Possible next steps, in order. Neither is recommended without a reason to expect slack:**

1. Run the 193 unknown k = 2 exported cuts, and the k = 2 cuts not reached, through U2's exact
   selector over U1 families. The relaxed oracle cannot resolve them cheaply.
2. Test k = 3 only on cuts outside the control family, under a node-capped oracle, with an
   explicit CPU-per-proof report.

**Fixture notes for consumers:**

- **Deviation: T = D.** The plan says "T containing all original targets", and I read that as
  the removed targets of the cut, which are all in D. If the coordinator wants every puzzle
  target (minus starts) in T, it is a one-line re-export. T is used only for ranking in U1.
- The sidecar lists `N`, `k`, `baseline_writes`, `removed_targets`, `anchor`, `roots`, `kind`,
  `with_anchor`, `differs_from_control`, `incumbent_len` and the oracle status and scope.
- A strict improvement for a cut means a replayable union of ≤ `baseline_writes` − 1 writes from
  S. It must still be spliced, squeezed and checked with `check_program` on the whole puzzle.


</details>


---
_Generated by [Claude Code](https://claude.ai/code)_
